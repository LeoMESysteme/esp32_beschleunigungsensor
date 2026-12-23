# Extensions around the bearing diagnosis: findings

[Summary of the study](../../../../docs/research/bearing-detection-improvements.md) · [Independent review](review_findings.md) · [Window, band, axes](window_findings.md) · [Relative alarm](relative_findings.md) · [Bearing diagnosis](../../../../docs/bearing-diagnosis.md) · [Glossary](../../../../docs/glossar-fehlersuche.md)

> **Research record of 2026-12-21.** Nothing on this page is in the firmware.

| | |
| --- | --- |
| Question | Which checks around the bearing diagnosis are worth adding: rejecting unusable cycles, detecting wheel flats, a severity trend, unbalance? |
| Data | 368 [public lab recordings](../../../../docs/research/real-bearing-data.md#1-data): CWRU, Ottawa, UORED and Paderborn (CC BY-NC); damaged cycles and wheel impacts were added artificially; some cycles are simulated |
| Result | The rejection rule discards 0 of 172 clean test records and 97 to 100 % of cycles with strong clipping, a detached sensor, dropouts or a strong knock |
| Outcome | Unusable-cycle rejection **recommended for adoption**; wheel flat, trend and unbalance only after a test on machine data |
| Rebuild | `ext_reject.py`, `ext_wheel.py`, `ext_trend.py`, `ext_cost.py` ([commands](#reproduce)) |
| Corrected 2026-12-22 | share of rejected cycles in the first table, range of bearings that rise again in section 3 |

Terms: *Tune part* and *test part* are the records used for choosing parameters and the records held out for scoring ([split](../../../../docs/research/bearing-detection-improvements.md#11-data-and-the-held-out-split)). *Found* means the damaged part is among the suspects, *alone* that it is the only suspect. *Package R* is the rule set that every variant is compared with ([rules](../../../../docs/firmware/order-analysis-design.md#39-other-geometries-and-the-package-r-rules)). A *cycle* is one measurement of the node, about 10.65 s long.

Detection improvement study, prefix `ext_`, 2026-12-21. Code: `ext_checks.py` (pure functions), tests in `test_ext.py` (20 tests, pass). None of the extensions changes `analysis.py` or the package R rules, so the bearing verdicts of the baseline stay exactly as they are and the cached simulated regression (`sim_cache.compare`) is unaffected by construction. All Paderborn numbers are **Paderborn (CC BY-NC; clarify with KAt before product use)**; this also applies to the Paderborn rows of every `ext_*.csv`.

**In short**

| # | Extension | Result on the test part | Node cost per axis and cycle | Verdict |
| --- | --- | --- | --- | --- |
| 1 | **Unusable-cycle rejection** `usable_cycle()` | rejects 0 of 172 clean test records [0-2.2 %] and 0 of 365 valid clean records in all; rejects 97-100 % of clipped (from half the peak), detached, dropout and strong-knock cycles, which lose up to 85 of 172 verdicts when not rejected | about 22 ms, under 1 KiB, 388 to 386 days | **adopt** |
| 2 | **Wheel flat detector** `once_per_rev()` | 0 false calls on 53 healthy test records [0-7 %] and 0 of 60 bench windows; finds injected once-per-revolution impacts in 41 of 53 records at 4 times and 52 of 53 at 8 times the band RMS; the order-1 line of the existing spectrum gives 15 of 53 false calls | about 5 ms, 0.5 KiB | **try on machine data** (no rail data) |
| 3 | **Severity / trend** `trend_quantities()` | UORED, same bearings: RMS in 2-4 kHz rises healthy to faulty in 20 of 20 bearings, Spearman 0.74 [0.71, 0.79] (test part 0.83 [0.79, 0.93]); the score in dB does not follow the stage (0.27 [0.01, 0.51]) | about 1 ms, 20 bytes plus the learned values | **try on machine data**; report amplitudes, not only scores |
| 4 | **Unbalance / misalignment** `shaft_lines()` | no labelled fault exists; healthy spread only: 1x repeats within 2 to 9 dB (5th to 95th percentile), 2x within 3 to 11 dB | none | **try on machine data** |

Battery days: tuned firmware, LoRa SF7, 7 Ah, 10 min interval, `interval_energy/budget.py`; all four checks together cost about 28 ms and change 388 days to 386 (1296 to 1293 at 1 h). *Note of 2026-12-22:* these days come from the energy model of 2026-12-21. The [present model](../../../../docs/firmware/interval-energy-budget.md) gives 374 days for the same case; the difference between the variants matters here, not the total. CPU times use the per-operation times of `order_analysis/budget.py`; the operation counts are assumed, nothing was measured on the board (`ext_cost.py`, `ext_cost.csv`).

## 1. Unusable-cycle rejection

### Rule set (`ext_checks.usable_cycle`)

Returns the reasons for a rejection; an empty list means the cycle may be diagnosed. One pass over the samples.

| Reason | Rule | Limit | Where the limit comes from |
| --- | --- | --- | --- |
| clipped | share of samples at 98 % of the rail or more | > 0.05 % | set before any record was scored; clean records reach at most 0.013 % (tune) |
| dropout | longest run of samples without change | ≥ 3 ms | set before; clean records reach 2 samples |
| flat | RMS is zero | – | – |
| far below the learned level | RMS against the learned healthy RMS of this axis | < 0.3 (-10 dB) | tuned on the tune part (first guess 0.1; the lowest clean tune record is at 0.65) |
| single knock | largest 50 ms block peak against the median block peak, and at most 3 blocks reach half of the largest | > 6 | tuned on the tune part (first guess 12; the largest lone peak of a clean tune record is 4.8) |
| speed | `analysis.phase()` fails, fewer than 16 revolutions, or the speed leaves the configured range | – | the chain's own checks, reported before the analysis |

- The rail is the sensor's full scale when it is known (the node knows it). Without it, as on the public records, the largest sample stands in for the rail (flat top test).
- The level rule needs a learned healthy RMS. For the test, the reference of each record is the median RMS of the healthy tune records of the same machine and condition (Paderborn, Ottawa), the bearing's own healthy record (UORED) or file 98 (CWRU).

### False rejections on clean records (`ext_reject.py features`)

| Part | Clean records | Rejected by the rule | Rejected by the chain itself (invalid) |
| --- | ---: | ---: | ---: |
| tune | 196 | 0 of 193 [0-2.0 %] | 3 (Ottawa profile B, speed ratio) |
| test | 172 | **0 of 172 [0-2.2 %]** | 0 |
| all | 368 | 0 of 365 [0-1.0 %] | 3 |

Simulated cycles (`ext_reject.py sim`, default bearing, 10.65 s, speed ramp, bench background, four faults and healthy at 0.08 g and 1 g, 20 seeds each): 0 of 200 rejected, with and without a known full scale.

### Corrupted cycles, test part (`ext_reject.py corrupt --split test`, 172 records)

Each test record is corrupted, analysed by the unchanged chain and checked by the rule. "Verdict changed" counts a different set of suspects; "detection lost" a damaged part that is no longer found; "new false call" a healthy record that becomes suspect.

| Corruption | Verdict changed | Detection lost | New false call | Chain invalid | Rejected by the rule [95 % CI] | Harmful and not rejected |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| clip at 0.8 of the peak | 1 | 0 | 0 | 0 | 85 (49 %) | 0 |
| clip at 0.5 of the peak | 14 | 0 | 0 | 0 | 171 (99.4 %) [97-100] | 0 |
| clip at 0.25 of the peak | 50 | 12 | 0 | 0 | 172 (100 %) [98-100] | 0 |
| clip at 0.1 of the peak | 71 | 21 | 0 | 0 | 172 (100 %) | 0 |
| scaled down 100x | 0 | 0 | 0 | 0 | 171 (99.4 %) | 0 |
| detached: 100x down plus noise at 3x that level | 131 | 82 | 0 | 0 | 167 (97.1 %) [93-99] | 1 |
| one knock, 1x the peak | 13 | 2 | 1 | 0 | 0 (0 %) [0-2] | 3 |
| one knock, 3x the peak | 51 | 13 | 0 | 0 | 21 (12 %) [8-18] | 11 |
| one knock, 5x the peak | 68 | 28 | 0 | 0 | 154 (90 %) [84-93] | 6 |
| one knock, 10x the peak | 106 | 60 | 0 | 0 | 172 (100 %) | 0 |
| one knock, 30x the peak | 131 | 85 | 0 | 0 | 172 (100 %) | 0 |
| dropout 5 ms (held sample) | 5 | 2 | 0 | 0 | 172 (100 %) | 0 |
| dropout 20 ms | 9 | 1 | 0 | 0 | 172 (100 %) | 0 |
| dropout 100 ms | 10 | 0 | 0 | 0 | 172 (100 %) | 0 |
| dropout 500 ms | 19 | 2 | 1 | 0 | 172 (100 %) | 0 |
| 2 % of the pulses lost | 0 | 0 | 0 | 65 | 65 (the chain's reason) | 0 |
| 10 % of the pulses lost | 0 | 0 | 0 | 170 | 170 | 0 |
| 5 pulses in a row lost | 0 | 0 | 0 | 172 | 172 | 0 |

The tune part (193 valid records) gives the same picture: clipping from half the peak 99-100 % rejected, detached 99.5 %, knocks 0 %, 22 %, 93 %, 100 %, 100 %, dropouts 100 % (`ext_reject_summary_tune.csv`).

### What it means

- **Corrupted cycles mostly lose a fault, they rarely invent one.** Over all corruptions the test part has 2 new false calls and several hundred lost detections. With a detached sensor the found fault is lost in 82 of the 172 cycles (119 of them from damaged bearings); with a knock of 10 times the peak in 60. This is the silent failure the rule prevents: without it the node reports "no suspect" with a valid quality state.
- **The pure scale-down changes no verdict** (the scores are contrasts in dB), so a level check is the only thing that can notice a sensor that has come off. It needs the learned level.
- **Small knocks are the gap.** A knock up to 3 times the largest sample of the record changes the verdict in 13 to 51 of 172 cycles and is rejected in 0 to 12 %. It is not larger than the impacts of a damaged bearing, so a peak rule cannot tell them apart; one clean tune record (Ottawa ball, profile C, trial 2) has a lone peak of 4.8 itself. Lowering the limit would reject clean cycles. Median-based statistics over several cycles (alarm only on a suspect that repeats) cover this gap better than a stricter rule.
- **Lost pulses are already handled by the chain.** No verdict changed; 2 % random loss makes 38 % of the cycles invalid, because the chain accepts only isolated single gaps on a 1 pulse per revolution train.
- **Clipping at 80 % of the peak is harmless** (1 verdict changed) and is rejected in half of the cycles. That is a loss of cycles, not of correctness; with the real full scale the rule only fires at the rail.

### Limits

- The corruption was applied to the 10 kHz signal. On the node, clipping and dropouts must be checked on the raw counts before the resampler, where a rail and a repeated sample are exact; after the resampler they are smeared.
- Without a known full scale, impacts that repeat with exactly the same height look clipped. That happens only in simulation without slip (`test_ext.py` documents it); the node passes its full scale.
- A loose sensor that rattles was not modelled. The "detached" case is one assumed model (level down 100 times, noise at 3 times that level).
- The level limit of 0.3 and the knock limit of 6 were lowered after the first tune run; at that time the summary of the clean test features had already been printed (largest test knock ratio 4.1, lowest level ratio 0.65). The limits were set from the tune values, but they are **not blind to the test part's clean statistics**. The corruption results on the test part were run once, after the limits were frozen.

### Node cost

About 8 simple operations per raw sample (maximum, square sum, change test, run length, block maximum): 284,000 samples × 8 × 9.65 ns = **22 ms** per axis and cycle (operation count assumed). Memory: 213 block maxima and a few counters, under 1 KiB. Battery: 388 to 386 days (tuned, 10 min), 1296 to 1294 days (1 h).

**Verdict: adopt**, as a quality state before the diagnosis (`invalid` with the reason). It makes no detection more accurate; it stops wrong "healthy" reports.

## 2. Wheel flat / once-per-revolution impacts (rail)

### Detector (`ext_checks.once_per_rev`)

The band envelope (2-4 kHz, the one the order analysis already computes) is averaged over all whole revolutions in 64 angle bins, with the phase from the speed pulses (synchronous average of the envelope). Noise and bearing impacts are not locked to the shaft and average out; an impact at a fixed wheel angle stays. Indicators: `ratio` = peak of the profile over its median, `z` = (peak − median) / (1.4826 × MAD of the profile). Suspect when **ratio ≥ 1.5 and z ≥ 8**. The limits were set on the healthy tune records (largest ratio 1.58 at z below 4, largest z 3.8), at about twice the largest z.

### False calls on clean real records (`ext_wheel.py features`)

| Part | Healthy records | Wheel flat suspect | Order-1 line of the envelope spectrum ≥ 16 dB (comparison) |
| --- | ---: | ---: | ---: |
| tune | 60 | 0 [0-6 %] | 20 [23-46 %] |
| test | 53 | **0 [0-7 %]** | 15 [18-42 %] |

On damaged bearings the detector fires in 1 of 136 tune and 5 of 119 test records: Paderborn (CC BY-NC) inner ring 1 of 40 and 4 of 40, UORED cage 1 of 4. An inner race fault in a load zone is modulated once per revolution, so this cross-talk is expected; the profile of such a record is wide (ratio 2.2, z 5 in the median), an impact is narrow.

### Detection of injected impacts

One impact per revolution (`signals.impacts(1.0, ...)`, 3 kHz ringdown, 0.7 ms) is added to every healthy record; Ottawa (varying speed) gets the same ringdown locked to its encoder pulses. The impact peak is given in multiples of the record's RMS in 2-4 kHz.

| Impact peak / band RMS | Tune part (60): suspect | Test part (53): suspect [95 % CI] | Test part: order-1 line (false calls included) |
| ---: | ---: | ---: | ---: |
| 0.5 | 0 | 0 [0-7 %] | 15 |
| 1 | 0 | 0 | 14 |
| 2 | 1 | 1 [0-10 %] | 13 |
| 4 | 49 | 41 [64-87 %] | 18 |
| 8 | 60 | 52 [90-100 %] | 44 |
| 16 | 60 | 53 [93-100 %] | 53 |

At 4 times the band RMS: CWRU 1 of 1, Ottawa 4 of 4, UORED 7 of 8, Paderborn (CC BY-NC) 29 of 40 (3.9 s records, 58 to 97 revolutions).

Bench background (`ext_wheel.py bench`, `signals.simulate(1.0, ...)`, 10.65 s, 1 pulse per revolution with 20 µs jitter, 20 seeds from 7000, impact size in g):

| Speed | 0 g (false calls) | 0.005 g | 0.01 g | 0.02 g | 0.04 g | 0.08 g | Order-1 line at 0.04 / 0.08 g |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 300 rpm (53 revolutions) | 0/20 | 0/20 | 0/20 | 0/20 | 16/20 | 20/20 | 0/20, 17/20 |
| 600 rpm | 0/20 | 0/20 | 0/20 | 0/20 | 20/20 | 20/20 | 2/20, 20/20 |
| 1500 rpm | 0/20 | 0/20 | 0/20 | 20/20 | 20/20 | 20/20 | 20/20, 20/20 |

- The detector needs about half the impact size of the order-1 line of the envelope spectrum and, unlike that line, raised no false call on a healthy real record.
- At 0.02 g and 300 to 600 rpm the z value is already clear (median 8 and 13) but the ratio stays below 1.5 (median 1.2 and 1.4): the ratio limit, which keeps the smooth once-per-revolution modulation of real machines out, sets the sensitivity.

### Limits

- **No rail data.** A wheel flat is a heavy, broadband impact on the axle box, far above the levels tested here; whether 2-4 kHz is the right band on an axle box is open. Rail joints and switches give single impacts that are not locked to the wheel and average out, but this was not tested.
- The simulated impact rings at 3 kHz, in the middle of the band; that favours the detector.
- A fixed limit on the ratio depends on the machine's own once-per-revolution modulation. A learned healthy profile (alarm on a rise of the ratio) would be the product form.

### Node cost

One phase interpolation and one add per stored envelope sample (2.5 kHz × 10.65 s × 200 ns, assumed) = **5 ms**; 64 sums and counts = 0.5 KiB. No effect on the battery days within rounding (388 to 387).

**Verdict: try on machine data** (axle box recordings with a wheel pulse). The function and its tests are ready; the limits are placeholders from four test rigs.

## 3. Severity / trend

`ext_trend.py`, `ext_checks.trend_quantities()`. UORED has 20 bearings, each recorded healthy (`_0`), developing (`_1`) and faulty (`_2`): the only public set here where one bearing is followed. Nothing was fitted, so all 20 bearings are used; the test part (8 bearings) is shown beside them. "Spearman, relative" correlates the stage (0, 1, 2) with the change from the bearing's own healthy record, pooled over the bearings; intervals by bootstrap over bearings (2000 draws). "Monotonic" counts bearings with healthy < developing < faulty (1 of 6 by chance).

| Quantity | Spearman, relative, 20 bearings [95 % CI] | Test part, 8 bearings | Faulty above healthy | Developing above healthy | Faulty above developing | Monotonic |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **RMS in 2-4 kHz** (equals the envelope level) | **0.74 [0.71, 0.79]** | 0.83 [0.79, 0.93] | 20/20 [84-100 %] | 20/20 | 14/20 | 14/20 |
| Line amplitude of the damaged part | 0.68 [0.62, 0.75] | 0.74 [0.60, 0.86] | 20/20 | 19/20 | 9/20 | 8/20 |
| RMS, whole band | 0.59 [0.37, 0.76] | 0.44 [-0.08, 0.88] | 18/20 | 18/20 | 14/20 | 12/20 |
| Score of the damaged part (dB) | 0.27 [0.01, 0.51] | 0.22 [-0.32, 0.66] | 14/20 [48-85 %] | 15/20 | 9/20 | 5/20 |
| Kurtosis in 2-4 kHz | 0.25 [-0.03, 0.50] | 0.13 [-0.30, 0.56] | 14/20 | 11/20 | 11/20 | 4/20 |
| Highest score of the four parts (dB) | 0.11 [-0.17, 0.36] | 0.10 [-0.44, 0.55] | 12/20 | 12/20 | 7/20 | 4/20 |

Pooled without the reference to the own healthy record, the correlations are lower (RMS in 2-4 kHz 0.58 [0.47, 0.70], line amplitude 0.50 [0.41, 0.62], score 0.12 [-0.04, 0.30]): the level of a healthy bearing differs from bearing to bearing, so a trend needs the bearing's own start value.

Size of the rise over the own healthy record (20 bearings): line amplitude of the damaged part, median +21 dB at both stages, at least 6 dB in 19 of 20; RMS in 2-4 kHz, median +14 and +15 dB, at least 3 dB in 19 of 20; score, median +5.9 and +3.1 dB, at least 6 dB in 10 and 7 of 20.

By fault type (5 bearings each, wide intervals): RMS in 2-4 kHz relative 0.69 (inner), 0.77 (outer), 0.77 (ball), 0.79 (cage); line amplitude 0.69, 0.75, 0.60, 0.71; score 0.50, 0.65, 0.08, -0.12.

Paderborn (CC BY-NC), three different bearings with damage extent 0 (K001), 1 (KA04), 2 (KI18), per condition (`ext_trend_paderborn.csv`): the score of the damaged part is ordered healthy < extent 1 < extent 2 at 1500 rpm (medians about 7, 26, 28 dB) but not at 900 rpm (9, 19, 16 dB); the line amplitude and the RMS in 2-4 kHz are **not** ordered by extent (extent 1 is above extent 2 in most conditions; at 900 rpm the healthy bearing has the highest RMS in 2-4 kHz). The extent is confounded with the bearing, the fault type and the mounting, so this says nothing about a trend on one bearing.

### What it means

- **There is evidence that amplitudes follow the damage on one bearing, and that the score does not.** The step from healthy to damaged is large and nearly always present (line amplitude and band RMS); the score in dB saturates or falls because the floor rises with the damage.
- **Developing to faulty is not resolved.** Only 7 to 14 of 20 bearings rise again from `_1` to `_2` (10 of 20 by chance). The quantities separate "healthy" from "damaged", not two damage stages. A severity scale cannot be built from these records.
- **Across different bearings there is no evidence** that any quantity orders the damage extent (Paderborn).
- The band RMS is not specific to a bearing fault: anything that raises the vibration in 2-4 kHz raises it. It is a trend value, not a diagnosis.

### Limits

- UORED's speed reference and bearing type are uncertain (`real-bearing-data.md`, section 5), which affects the line amplitude and the score but not the RMS values.
- The three records of a bearing were taken at different times; a change of the mounting or the gain between them would look like a trend. The raw offsets of the files differ strongly between stages, so this cannot be excluded.
- Three points per bearing; the within-bearing correlation takes few values.

### Node cost

The line amplitudes are already computed; the band RMS is one multiply-add per 10 kHz sample (about 1 ms). Learned healthy values per component and the band RMS: 20 bytes in NVS.

**Verdict: try on machine data.** Without waiting for that: send the line amplitude in g and the band RMS next to the score in every result (`trend_quantities()` returns them with the rise over the learned values), because the score alone hides the size of the damage. This supports the "alarm on a rise over a learned level" proposal of `real-bearing-data.md`.

## 4. Unbalance and misalignment indicators

`ext_checks.shaft_lines()` reads the amplitudes at shaft orders 1, 2 and 3 from the raw order spectrum that the chain already computes (`raw_g`); `shaft_indicator()` gives `unbalance_db` (rise of 1x over the learned value) and `misalignment_db` (rise of the ratio 2x / 1x). **No public record here has a labelled unbalance or misalignment, so nothing about detection can be said.** The healthy spread shows what a node would learn as normal (`ext_shaft_spread.csv`; "beyond 6 dB" counts records more than 6 dB from the median of the other records of the group):

| Group | n | 1x: 5th to 95th percentile | 1x beyond 6 dB | 2x: 5th to 95th percentile | 2x beyond 6 dB | 2x / 1x beyond 6 dB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Paderborn (CC BY-NC) K001, 1500 rpm, 3 conditions, 20 repeats each | 60 | 6.1 to 8.7 dB | 0 to 1 per condition | 3.1 to 7.3 dB | 0 to 1 per condition | 0 to 1 |
| Paderborn (CC BY-NC) K001, 900 rpm, 20 repeats | 20 | 7.6 dB | 1 | 11.3 dB | 3 | 6 |
| Paderborn (CC BY-NC) KA04 and KI18, 8 groups of 20 | 160 | 2.1 to 8.9 dB | 0 | 4.1 to 10.8 dB | 0 to 3 per group | 0 to 4 per group |
| Ottawa healthy, 4 speed profiles | 12 | 5.0 dB | 1 | 7.6 dB | 0 | 1 |
| CWRU, 8 files | 8 | 17.4 dB | 5 | 12.9 dB | 3 | 4 |
| UORED, 20 healthy bearings | 20 | 52.6 dB | 15 | 34.1 dB | 15 | 13 |
| UORED, a bearing's later records against its healthy record | 40 | 40.7 dB | 25 | – | – | 24 |

- **On one machine at one operating point the 1x line repeats within 2 to 9 dB** (3.9 s records). A single-cycle alarm at +6 dB would have raised 2 false alarms in 80 healthy Paderborn (CC BY-NC) cycles; the 2x line and the ratio scatter more (up to 6 of 20 at 900 rpm). The amplitudes are small (1x about 0.001 to 0.003 g), close to the noise of a short window.
- **The level depends on the machine and the operating point.** Between the three Paderborn bearings (each a new assembly) the 1x median differs by up to a factor 4 at the same condition, and the ratio 2x / 1x by up to 12 dB. Only a value relative to the node's own learned state is usable.
- **UORED and CWRU are not usable for this:** the lines differ by 13 to 53 dB between files. For UORED this again points to the unclear speed reference (the line is read at the wrong order when the file speed is off).

**Proposal:** per speed class, learn the median of 1x and of 2x / 1x over the learning phase; report `unbalance_db` and `misalignment_db` as medians over several cycles (for example the last 6); alarm level to be set on machine data, starting from +6 dB for 1x and +10 dB for the ratio, which lie outside the healthy spread seen here. An accelerometer measures 1x weakly at low speed (acceleration falls with the square of the speed), so the indicator needs a minimum speed and the raw path down to the shaft frequency.

**Node cost:** three look-ups in an existing spectrum; 12 bytes of learned values per speed class.

**Verdict: try on machine data.** Not validated here; cheap to carry along as reported values.

## Looked at on the test part

- **Rejection:** the first-guess limits were fixed before any record was scored. The clean features of both parts were printed in one run; then the level and knock limits were lowered from the tune corruption run (see the limits of section 1). The corruption test on the test part ran once with frozen limits.
- **Wheel flat:** the first-guess limits (ratio 2, z 12) were replaced by ratio 1.5, z 8 from the healthy tune records alone; the test features, the injection test and the bench run came after that and nothing was changed afterwards.
- **Trend and shaft lines:** nothing fitted; tune and test parts are both reported.

## Reproduce

```powershell
$py = "../../../.venv/Scripts/python.exe"   # from the script folder
cd tools/research/detection_improvements
& $py -I test_ext.py
& $py -I ext_reject.py features --cache <cache>
& $py -I ext_reject.py corrupt --cache <cache> --split tune --workers 3
& $py -I ext_reject.py corrupt --cache <cache> --split test --workers 3
& $py -I ext_reject.py sim --background <stage3-quiet60-20261204.xyz>
& $py -I ext_wheel.py features --cache <cache>
& $py -I ext_wheel.py inject --cache <cache>
& $py -I ext_wheel.py bench --background <stage3-quiet60-20261204.xyz>
& $py -I ext_trend.py --cache <cache>
& $py -I ext_cost.py
```

CSV files in `results/`: `ext_reject_features.csv`, `ext_reject_records_tune.csv`, `ext_reject_records_test.csv`, `ext_reject_summary_tune.csv`, `ext_reject_summary_test.csv`, `ext_reject_sim.csv`, `ext_wheel_features.csv`, `ext_wheel_inject.csv`, `ext_wheel_bench.csv`, `ext_trend_records.csv`, `ext_trend_stats.csv`, `ext_trend_paderborn.csv`, `ext_shaft_records.csv`, `ext_shaft_spread.csv`, `ext_cost.csv`.
