# Recurring impacts and the stage A threshold, explained

[Project overview](../../README.md) · [How fault detection works](../fault-detection.md) · [Event detection](ereigniserkennung.md) · [Study note](impact-threshold-study.md) · [Baseline v2 design](baseline-v2-design.md) · [Known limit](baseline-v2-design.md#known-limit-recurring-impacts-of-varying-strength) · [Figure generator](../../tools/research/impact_threshold/figures.py)

**Status, 2026-12-25: rule B was chosen on 2026-12-18 and is in the firmware.** The preset `machine` uses it with `z` = 4, the rail presets keep stage A, and `trigger impact 2..8|off` changes it ([port](impact-rule-firmware.md)). A node updated from an older settings format keeps the rule off until you set it. It has not been checked with real impacts on the board. On this page "today" and "stage A" mean the firmware of 2026-12-18, without rule B.

Some machines knock during normal work. This page explains why today's rule reports many of those knocks, how the new rule avoids it and what that costs. The [study note](impact-threshold-study.md) of 2026-12-18 is the full record; this page tells the same story in order, with pictures, and gives the source of every number. Apart from the bench recordings in [section 5.6](#56-the-bench-recordings), all data are synthetic 1 s windows replayed in Python.

**How to read the sources.** `validation.csv` and the other result files are in [`tools/research/impact_threshold/`](../../tools/research/impact_threshold/). "Pooled" means the sum of the column `events` divided by the sum of the column `windows` / 3,600 over the rows named. `figures.py` means the printed output of [`figures.py`](../../tools/research/impact_threshold/figures.py), run as in [section 10](#10-rebuild-the-figures). Two kinds of numbers are **not** in the result files: the reviewers' runs (marked *reviewer*) and two short check runs of this page (marked *check run*).

## In one minute

- **The problem.** Stage A sets its trigger just above the strongest *learned* windows. When a machine knocks regularly but with varying strength, the trigger lies among the knocks, and every knock that is a little harder than the learned ones is an event. The knock check on the bench gave 14 events in 135 armed windows (`recordings.csv`, recording `abnahme-a-klopfen-20261216-135050`, rule `stage_a`, column `events`).
- **The chosen fix** (option **B**, `cluster_z4_run_v2`, called **v2** here). Recognise the knocks as a group of their own, the *impact cluster*, describe how much their strength varies, and put the trigger four standard deviations above the typical knock. A second test catches a level that rises underneath the knocks.
- **How well it works.** With recurring impacts of varying strength, v2 gave **10 events in 666 run-hours** (0.015 per hour) where stage A gave 63,666 (95.6 per hour) in the same runs (`validation.csv`, 18 recurring-impact rows, pooled). On the knock recording it gave **0 events instead of 14** (`recordings.csv`).
- **What it costs.** After impacts were learned, a single extra impact must be 5 to 20 times the typical impact to be detected, where stage A needs 1.5 to 3 times (`validation_detail.csv`, column `min95`, [section 7](#7-the-trade-off-false-events-against-sensitivity)). On a quiet machine nothing changes: 0.4 m/s² is detected with and without the rule.
- **The known weakness.** A rare group of harder impacts (1 to 5 % of them) that the learned set does not cover gives 0 to 38 events per hour, without end (`validation.csv`, rows `hard*`).
- **The rejected third version** (v3) learned such groups, but it also learned a fault that grew to ten times the normal impact without a single event ([section 6](#6-the-rejected-third-version)).
- **Decided on 2026-12-18:** option B, because the target is slowly developing damage. It stays configurable per preset, so machines where single impacts matter can use another option ([section 8](#8-the-decision-options-a-to-d)).

## 1. What stage A does

The node cuts the signal into 1 s windows and computes nine values per window: RMS, peak and kurtosis on each of X, Y and Z. Each of the nine is a *channel* ([design, section 4](baseline-v2-design.md#4-definitions)).

1. **Learning.** For a set time (default 1 h, 2 min in the bench check) every window is stored in the learned set.
2. **Band.** From the learned set each channel gets a `center` (median), a `spread` (1.4826 × the median absolute deviation) and `hi`, the 99 % quantile.
3. **Trigger.** `trigger = max(hi + k × spread, floor)` with `k` = 3. A window above the trigger of any channel starts an event. The floors are 0.1 m/s² RMS, 0.5 m/s² peak and 6 for kurtosis.
4. **Armed and learning on.** In continuous mode, windows that stay inside the end line keep being learned, and the band is recomputed every 10 learned windows.

This works well for a steady machine: on the 70 min quiet bench recording stage A gave 0 events and detects an added impact of 0.4 m/s² (`recordings.csv`, `v2a-quiet-70min`, columns `events` and `min95`).

## 2. Why recurring impacts of varying strength break it

Picture a knock every 3 s. About a third of the windows hold a knock, two thirds are quiet. The 99 % quantile `hi` then lies among the strongest learned knocks, but `spread` is computed over all windows and therefore describes the quiet ones. `k × spread` is tiny compared with how much the knocks vary, so the trigger ends up just above the knocks that happened to be learned.

![The 120 learned peak values of a synthetic knock-like run on a log axis. Quiet windows sit near 0.22 m/s², 37 impact windows between 0.4 and 2.7 m/s². The stage A trigger at Q99 plus 3 spreads lies at 2.09 m/s², inside the impacts. The new rule puts its trigger 5.8 standard deviations of the log strength above the cluster median of 1.04 m/s², at 9.2 m/s².](figures/impact-threshold/learned-set-lines.svg)

*Figure 1.* The learned set of a synthetic knock-like run at the moment of arming (seed 4: one impact every 3.1 s, peaks varying by 50 %, 2 min of learning). Stage A's peak trigger is 2.09 m/s² (`figures.py`, `knock lines`, `stage_on`). Under the generator's log-normal law 3.6 % of all knocks exceed it, about 42 per hour on the peak channel alone (`above_stage`). The RMS and kurtosis channels have their own lines and add more.

What that does over time:

![Peak of every window of the same run over 420 s. In the 5 armed minutes, the stage A line sits at about 1.8 to 2 m/s², just above most knocks, and 9 knocks start events. The line of the new rule sits between 7 and 14 m/s² and starts no event.](figures/impact-threshold/knock-timeline.svg)

*Figure 2.* The same run. The lines are the smallest single impact that would start an event in a quiet window, read from the unchanged replay with a probe, so they include all three channels. Stage A starts 9 events in 5 armed minutes, 6 of them on kurtosis and 3 on peak; v2 starts none (`figures.py`, `knock`).

**The real bench check behaves the same way.** In the knock recording of 2026-12-16 the replay gives the 14 events the device started, 2 on peak and 12 on kurtosis, in 135 armed windows (`recordings.csv`, `stage_a`, columns `events`, `ev_peak`, `ev_kurt`). Simply raising the settings does not solve it: `q999_k10` (Q99.9 and `k` = 10) still gives 4 events there, and on synthetic data it leaves 24 to 30 events per hour ([section 5](#5-results-round-by-round)).

## 3. How the new rule works

The rule keeps everything of stage A (center, spread, `hi`, floors, learning, end lines, drop side) and adds two things per channel. The formulas are in the [study note, section 5](impact-threshold-study.md#5-the-recommended-rule) and in [`rules.fit_channel`](../../tools/research/impact_threshold/rules.py).

### The impact cluster line, in six steps

1. **Split off the impacts.** Every learned value more than 6 spreads above the center belongs to the *impact cluster*. In Figure 1 the split is at 0.39 m/s² and 37 of 120 learned windows are above it.
2. **Only act when there is a real cluster:** at least 8 members and at least 1 % of the learned set. Otherwise the channel keeps the stage A line, so rare single impacts on a quiet machine still trigger.
3. **Find the typical impact:** the median of the cluster (1.04 m/s² in Figure 1).
4. **Measure how much the impacts vary:** treat their strength as log-normal and take its standard deviation `sigma` from the upper half of the cluster, as the larger of two estimates (from the +1 sigma and the +2 sigma quantile). The second estimate exists because of the first failure ([section 5.2](#53-round-1-the-first-rule-fails-and-is-revised)). In Figure 1, `sigma` = 0.37.
5. **Put the trigger `z` = 4 standard deviations above the median**, widened while the cluster is small: `z_n = z × (1 + (z² + 1) / n)` for `n` members. With 37 members `z_n` = 5.8, with 1,000 it is 4.07. The trigger is `median × exp(z_n × sigma)`, 9.2 m/s² in Figure 1. For RMS the same is done on the energy above the background.
6. **The end line** sits at 75 % of that margin, so nearly all learned impacts stay inside it and keep being learned.

The channel's trigger is the larger of the stage A trigger and this impact trigger.

### The sustained-rise test

The impact line lies far above the quiet windows, so a real rise of the machine level *between* the knocks would no longer trigger. The second part restores that. Each channel also keeps a *body* trigger, the stage A line computed over the quiet windows only, and counts how many windows in a row it stays above it. If that run becomes 2 windows longer than the longest run seen while learning, an event starts. Without it, a level step of ×2 under an impact process was missed in 4 of 16 selection runs; with it, all were found ([section 5.7](#57-load-steps-and-steady-vibration)).

## 4. How the data sets were built and kept independent

### The synthetic windows

[`datasets.synthetic`](../../tools/research/impact_threshold/datasets.py) produces one row of RMS, peak and kurtosis per second ([inputs](../../tools/research/impact_threshold/datasets.md#options-used-by-the-study)):

- **Background:** the window statistics of Gaussian noise at the quiet bench level (0.05 m/s² RMS), optionally with a slow ±8 % swing or a level step.
- **Impacts:** mean peak 1 m/s², strength varying by 33, 50 or 65 % (the range measured in the knock check), log-normal unless a case says otherwise. Exact periods of 3, 5 and 8 s, or hand-like timing at 3.1, 5.3 and 8.4 s with 0.15 s jitter.
- **Three channels, not nine:** each row holds the maximum over three axes. A node judges nine channels, so its rates can be up to three times those here.
- **Each run** has the learning time plus 3,600 armed windows, one armed hour.
- **Single impact probe:** every 7th armed window without an impact and without an event is judged a second time with an added impact of 0.1 to 50 m/s². `min95` is the smallest amplitude of that grid from which at least 95 % of the probes trigger. The grid steps by about 1.5, so `min95` is a grid value, and "NA" in the files means not reached at 50 m/s².

### Selection first, then confirmation on fresh seeds

![Six steps from left to right: selection on seeds 0 to 3 chose v1; round 1 on seeds 500 to 505 failed v1 in the case mix, which became v2; round 2 on seeds 700 to 705 passed v2; review 1 failed v2 with a rare hard group, which became v3; round 3 on seeds 900 to 905 passed v3; review 2 failed v3 with a growing fault, and the recommendation went back to v2.](figures/impact-threshold/study-flow.svg)

*Figure 3.* The order of the study. Each step uses seeds that no earlier step saw, and the rule under test was frozen before its step.

| Step | Seeds | What was added | Recurring-impact rows, run-hours | Result file |
| --- | --- | --- | ---: | --- |
| Selection | 0 to 3 | `steady`, `regular`, `jitter`, `slip`, `gamma`, `dense`, `load`; all 16 candidate rules | 8 rows, 264 h | `selection.csv` |
| Round 1 | 500 to 505 | `mix`, `dense` 1.5 and 2.4 s, `sparse`, `loud` | 11 rows, 480 h | `validation_round1.csv` |
| Round 2 | 700 to 705 | `mix3`, `uniform` | 13 rows, 516 h | `validation_round2.csv` |
| Review 1 | 9100 to 9105, 9200 to 9203 | a rare group of harder impacts | *reviewer* | none |
| Round 3 | 900 to 905 | rare hard groups, heavy tails, drift, smaller level steps, 1 h of learning | 18 rows, 666 h | `validation.csv` |
| Review 2 | 12000 to 12003, 12100 to 12103 | growing faults, bursts, groups that appear late | *reviewer* | none |

Run-hours are the pooled `windows` / 3,600 of the rows of `regular`, `jitter`, `slip`, `gamma`, `mix`, `mix3`, `uniform`, `sparse`, `loud` and `drift` that each file holds.

How independence was kept, and where it is weaker:

- **Seeds per scenario.** [`study.run`](../../tools/research/impact_threshold/study.py) gives each scenario the seed `1000 × seed + scenario number`, so no two scenarios share random numbers.
- **New cases in every round.** Each round added cases that the rule had not seen, which is what found both failures.
- **Code hashes.** [`runs.csv`](../../tools/research/impact_threshold/runs.csv) stores the time and the hashes of `rules.py`, `datasets.py` and `study.py` for every result file. All six rows carry the same hashes: round 3 ran first, and the selection and rounds 1 and 2 were then repeated with the final code so that every file has every rule. The order of freezing before rounds 1 to 3 is documented only in the study note.
- **Not reproducible from the files:** the reviewers' runs and the development run of v3 on seeds 9100 to 9105 ([study note, section 2](impact-threshold-study.md#selection-and-confirmation)).
- **The knock recording is a regression case, not a confirmation:** it motivated the work and set the generator's spreads.

## 5. Results round by round

### 5.1 The overview

![Pooled events per hour per rule and round on a log axis. Stage A stays at about 95 to 106 per hour, Q99.9 with k 10 at 24 to 30, tail2 at 62 to 69. v1 jumps to 1.1 per hour in round 1. v2 and v3 stay at 0.004 to 0.015 per hour, below the target of 0.1.](figures/impact-threshold/false-alarms-by-round.svg)

*Figure 4.* False events per hour with recurring impacts of varying strength, pooled per round. The ringed marker is the rule that was frozen for that round.

| Rule | Selection, 264 h | Round 1, 480 h | Round 2, 516 h | Round 3, 666 h |
| --- | ---: | ---: | ---: | ---: |
| Stage A (`stage_a`) | 26,505 events, 100.4/h | 50,286, 104.8/h | 54,524, 105.7/h | 63,666, 95.6/h |
| `q999_k10` | 30.1/h | 30.1/h | 28.6/h | 24.4/h |
| v1 (`cluster_z4_run_v1`) | 6, 0.023/h | **543, 1.13/h** (frozen) | 474, 0.92/h | 782, 1.17/h |
| **v2 (`cluster_z4_run_v2`)** | 1, 0.004/h | 3, 0.006/h | **6, 0.012/h** (frozen) | **10, 0.015/h** |
| v3 (`cluster_z4_run`) | 1, 0.004/h | 3, 0.006/h | 5, 0.010/h | 10, 0.015/h (frozen) |

Source: pooled `events` and `windows` of the four result files over the rows named in [section 4](#selection-first-then-confirmation-on-fresh-seeds); also printed by `figures.py` as `rounds`. The target was at most 0.1 events per hour.

### 5.2 Selection: what did not work

Seeds 0 to 3, all 16 candidates (`selection.csv`, column `per_hour`; the table is in the [study note, section 4](impact-threshold-study.md#4-selection)):

- **Higher quantile, wider margin, upper-tail width, extreme-value fit:** `q999_k10` 7.89 to 51.17, `tail2` 23.28 to 100.33, `gpd` 2.31 to 22.83 events per hour. None comes near 0.1.
- **Impact cluster:** with `z` = 4 at most 0.03 per hour in every column; `z` = 3 gives 0.25 to 3.25, `z` = 5 is silent but needs 30 to 50 m/s² for a single impact (`selection.csv`, `min95`).
- **Choice: v1**, the cluster line with `z` = 4 plus the sustained-rise test.

### 5.3 Round 1: the first rule fails and is revised

v1 failed in the new case `mix` (70 % soft and 30 % hard impacts): 525 events in 18 h, 29.17 per hour, up to 202 in one run (`validation_round1.csv`, `mix`, `cluster_z4_run_v1`). Its spread estimate came from one quantile that could fall among the soft impacts; the line then sat just above them, and every hard impact triggered, without end. **v2** takes the larger of two spread estimates. On the same seeds `mix` gives 0 events (column `cluster_z4_run_v2`), but those numbers are not independent: the fix was made on them.

### 5.4 Round 2 and the first review

v2 passed round 2 on new seeds: 6 events in 516 run-hours, never more than one in a run (`validation_round2.csv`). The new cases `mix3` and `uniform` gave 0.

The independent review then tried a rarer hard group: impacts of 1 and 3 m/s², of which 1 to 5 % are the hard ones. v2 gave 7 to 59 events per hour except for a 5 % group after 10 min of learning (*reviewer*, [study note, section 6.2](impact-threshold-study.md#62-second-round-review-and-second-revision)). The quantiles simply cannot see a group below about 2 % of the impacts. This led to v3 ([section 6](#6-the-rejected-third-version)).

### 5.5 Round 3 and the rare hard groups

Round 3 confirmed v3, and v2 gave the same numbers in all recurring-impact rows: **10 events in 666 run-hours**, at most one per run (`validation.csv`, pooled, column `worst_run` ≤ 1). Ten events in 666 h bound the true rate at 0.025 per hour with 95 % confidence (one-sided Poisson bound). Stage A gave 40.41 to 142.96 events per hour in the same rows (`per_hour`).

The rare hard groups are where v2 and v3 differ:

![Thirteen rows of round 3 with a rare group of harder impacts. Stage A gives 42 to 102 events per hour, v2 0 to 38, v3 0 to 3.](figures/impact-threshold/hard-groups.svg)

*Figure 5.* Events per hour with a rare group of harder impacts (`validation.csv`, cases `hard1`, `hard2`, `hard5`, `hard2v`, `hard5far`, column `per_hour`).

- **v2** gives 0 to 38 events per hour, and they do not stop: 1 h of learning removes them only for a 5 % group (0), not for 1 % (13.33) or 2 % (22.33).
- **v3** gives 92 events in the 78 runs, at most 3 per run, because it learns the group after three events.
- **Heavy tails** (log-Student-t strengths) are not covered either: v2 gives 2.33 events per hour with 5 degrees of freedom and 4.67 to 7.83 with 3 (`logt5`, `logt3`).
- **Dense impacts** (one every 1.5 s): there is no quiet body left and the rule equals stage A: 69 events in 6 h with 2 min of learning and 53 with 1 h, the same as stage A. At 2 and 2.4 s it gave 0. `q999_k10` gave 0 at 1.5 s (`validation_detail.csv`, case `dense`, column `events`).

### 5.6 The bench recordings

| Recording | Armed windows | Stage A | v2 | `min95` on X, stage A → v2 |
| --- | ---: | ---: | ---: | ---: |
| Quiet, 70 min | 3,615 | 0 | 0 | 0.4 → 0.4 m/s² |
| Two short window checks | 29 each | 0 | 0 | 0.4 → 0.4 m/s² |
| Knock every 3 s, 2 min learning (regression case) | 135 | **14** | **0** | 2 → 20 m/s² |

Source: `recordings.csv`, columns `windows`, `events`, `min95`. Zero events in 135 windows only bound the rate at 80 per hour (3 / 135 s), so the knock recording shows that the fix works there, not that it meets 0.1 per hour.

### 5.7 Load steps and steady vibration

- **A level step of ×2 under impacts** was found in 16/16, 24/24, 24/24 and 24/24 runs of the four files (`load`, column `step_found`). Without the sustained-rise test (`cluster_z4`) 12/16.
- **Smaller steps** (×1.3, ×1.5, two rises of ×2): 30/30 found by v2, 28/30 by stage A (`validation.csv`, case `step`, column `step_found`).
- **Steady vibration** without impacts: v2 is identical to stage A, because no cluster forms (`steady`, 0.86 events per hour for both in round 3).

## 6. The rejected third version

**What v3 added.** It encloses the third-largest learned value `R` with a margin (trigger 25 %, end line 12.5 % of the log distance beyond `R`), and it learns three impacts above the end line that recur within the horizon. That fixed the rare hard groups of Figure 5.

**Why it was rejected.** The end line lies above `R`. An impact a little harder than `R` is therefore learned as an ordinary window, with no event and nothing to report. After three such impacts `R` has moved up, and both lines with it. Nothing limits how far. A fault that grows in small steps climbs this ratchet silently.

![A two-hour armed run with a fault impact once per minute growing from 1 to 10 m/s². The v2 detection line stays at 3.4 to 4.6 m/s² and every fault impact from 4.5 m/s² on starts an event, 44 in all. The v3 line climbs with the fault from 3.5 to about 40 m/s² and starts no event.](figures/impact-threshold/v3-growing-fault.svg)

*Figure 6.* The growing-fault case rebuilt with this repository's generator (seed 12000: 1 h learning, normal impacts every 3.1 s with spread 33 %, one fault impact per minute growing by 2 % per minute to 10 m/s²). v2 starts 44 events, all at fault impacts, the first at 4.5 m/s². v3 starts none, and its smallest detectable impact climbs from 3.5 to about 40 m/s² (`figures.py`, `fault`). Until about 55 min both lines coincide, so only the red one shows. v2's line also creeps up to about 4.6 m/s² while fault impacts below its end line are learned, but the end line caps that.

| Growing fault, 4 runs | v2 | v3 | Source |
| --- | --- | --- | --- |
| Reviewer, seeds 12000 to 12003 | 35 to 53 events, the first at 3.4 to 5.4 m/s² | **0 events in 4 of 4 runs**; `min95` 5 → 50 m/s² | *reviewer*, [study note, section 6.7](impact-threshold-study.md#67-review-of-the-third-version) |
| This page, same seeds, own construction | 43 to 51 events at fault impacts, the first at 3.8 to 4.6 m/s² | **0 events at fault impacts in 4 of 4 runs** (1 other event in one run) | *check run*, `figures.py --fault-check` |

The reviewer's code is not in the repository, so the check run is a rebuild of the case, not a reproduction of the exact runs. Both agree on the point that matters. The review also found that the design's reference (`center`, `spread`, `lo`, `hi`) does not move while impacts grow, so it cannot catch this either, and that a "level learned" notice would fire about 0.7 times per hour on a healthy process (*reviewer*).

**The judgment.** v2 fails visibly (it keeps reporting a group it has not learned), v3 fails silently. The study therefore recommends v2 with its known limit. That choice was made after all results were seen and was not confirmed by a further round.

## 7. The trade-off: false events against sensitivity

Silence has a price. Once impacts are part of the learned state, a single extra impact must stand out from the learned impacts to be detected.

![Two panels, 1 h and 2 min of learning, min95 per spread of the learned impacts. With 1 h of learning: A 1.5 to 3 m/s², B 5 to 20, C 3 to 12, C' 3 to 8, D 3 to 5. All far above the 0.4 m/s² of a quiet machine.](figures/impact-threshold/weakest-impact-by-spread.svg)

*Figure 7.* Smallest single impact detected in 95 % of the probes, after impacts of 1 m/s² mean peak were learned (`validation_detail.csv`, cases `regular` and `jitter`, column `min95`; C' from the check run of [section 8](#8-the-decision-options-a-to-d)). Each bar spans six run groups (three periods, two timings).

![Options as points: false events per hour against the median weakest detected impact, 1 h of learning. A at 62 per hour and 2 m/s², D at 7 per hour and 5, C' at 1.2 per hour and 5, C at 0.5 per hour and 6.5, B at 0.03 per hour and 8.](figures/impact-threshold/trade-off.svg)

*Figure 8.* The trade-off with the default learning time of 1 h. Lower left would be better, and no option gets there.

Why no amplitude line can do better: a window with a single impact as large as the learned ones looks exactly like a learned window. Stage A's sensitivity of 1.5 to 3 m/s² is the same property that gives its 61 to 62 false events per hour, because its line lies inside the learned impacts. Only timing can tell them apart, which is what the optional [gap gate](impact-threshold-study.md#optional-gap-gate) uses; it needs recordings of a real regular process first.

Worst cases for v2 (`validation_detail.csv`, `min95`): rare impacts once a minute need 20 m/s² after 1 h of learning and more than 50 m/s² after 10 min (stage A 0.8); fixed mode with 2 min of learning needs 8 to more than 50 m/s².

## 8. The decision: options A to D

**Option B was chosen on 2026-12-18**, configurable per preset. Questions 3 and 4 below stay open. The rail presets keep stage A until a vehicle recording exists.

The numbers are from round 3, continuous mode, impacts of 1 m/s² mean peak every 3 to 8.4 s, cases `regular` and `jitter`. `min95` is given for spreads of 33 / 50 / 65 %.

| Option | False events per hour, 1 h learning | Same, 2 min learning | `min95` in m/s², 1 h learning | Same, 2 min learning | What it means in practice |
| --- | ---: | ---: | ---: | ---: | --- |
| **A.** Stage A as today | 61.17 to 62.44 | 139.54 to 142.0 | 1.5 to 2 / 2 to 3 / 2 to 3 | 1.5 to 2 / 1.5 to 2 / 1.5 to 3 | Every somewhat harder impact is an event: about one a minute on a knocking machine. Most sensitive, unusable as an alarm there |
| **B.** v2, `z` = 4 (**chosen**) | 0 to 0.06 | 0 to 0.04 | 5 / 8 to 12 / 12 to 20 | 5 to 8 / 12 to 20 / 20 to 30 | Quiet on a learned impact process. A single new impact must be 5 to 20 times the typical one. A rare new hard group triggers at every impact, visibly |
| **C.** Same rule, `z` = 3, as in the result files | 0.44 to 0.56 | 0.5 to 0.8 | 3 to 5 / 5 to 8 / 8 to 12 | 3 to 5 / 5 to 8 / 8 to 12 | About one event every two hours; impacts about a third smaller are found. **Measured with the v3 form**, see below |
| **C'.** v2 form with `z` = 3 (check run) | 1.19 to 1.24 | 1.24 to 1.46 | 3 / 5 / 8 | 3 to 5 / 5 to 8 / 8 to 12 | What option C costs if built on v2, as the recommendation implies: about one event per hour |
| **D.** Settings only: `quantile 99.9`, `k` 10 | 6.87 to 7.3 | 38.63 to 40.39 | 3 / 3 to 5 / 5 | 2 to 3 / 3 to 5 / 3 to 5 | Available today without new firmware. About seven events per hour remain. The only option that is quiet when an impact is in most windows |

![Two panels, 1 h and 2 min of learning, false events per hour against the smallest impact found. After 1 h: A 62 per hour, D 7, C' 1.2, C 0.5, B 0.03. After 2 min: A 141, D 39, C' 1.4, C 0.6, B 0.02. B finds impacts from 5 to 20 m/s² after 1 h and 5 to 30 m/s² after 2 min.](figures/impact-threshold/trade-off-learning-time.svg)

*Figure 9.* The same options with both learning times. Set on the website how many false events you accept, and see which option remains and what it still finds.

Sources: A, B, C and D from `validation.csv` (`per_hour`, rows `regular` and `jitter`, modes `cont3600` and `cont120`, rules `stage_a`, `cluster_z4_run_v2`, `cluster_z3_run`, `q999_k10`) and `validation_detail.csv` (`min95`). C' from the *check run* `figures.py --option-c`: the same 108 runs per mode with `Rule(z=3, run=True)`; its numbers are stored as `OPTION_C_V2` in [`figures.py`](../../tools/research/impact_threshold/figures.py). The same command reproduces the `cluster_z3_run` column of `validation.csv` exactly when that rule is used, so the runs are the same.

The questions behind the decision, as in the [study note](impact-threshold-study.md#decision-needed):

1. **Is the lower sensitivity in the learned impact state acceptable?** If not, the choice is A (an event at every harder impact) or a rule that uses timing (gap gate).
2. **`z` = 4 or 3?** Note that C was measured with the v3 form; the v2 form costs about twice as many events (C').
3. **How is a strength group handled that the learned set does not hold?** v2 does not learn it and keeps reporting it; v3 learned it and hid a growing fault. A guarded form (freeze `R`, cap its growth, or report every rise) is untested open work.
4. **Gap gate later**, after recordings of a real regular process ([measurement protocol](impact-threshold-study.md#11-measurement-protocol-for-new-recordings)).
5. **Dense impacts:** D is the setting for machines with an impact in most windows.

The study recommends **B**, with D documented for dense impacts and the rare hard group accepted as a documented limit.

## 9. Inconsistencies found while checking

All tables of the study note's sections 4, 6.1, 6.2 and 6.3 were compared cell by cell with the result files (522 cells: `per_hour`, and `events` and `worst_run` where given); they match. The decision table, the pooled 10 events in 666 h, the 95 % bound, the hard-group ranges and the recording rows match as well. Found:

1. **Option C is not "the same rule with `z` = 3".** Its numbers come from `cluster_z3_run`, which is `Rule(z=3, run=True, recur=3, anchor=0.25)` in [`rules.py`](../../tools/research/impact_threshold/rules.py): the rejected v3 form. The study note says that both versions give the numbers of rows B and C; that holds for B (identical columns) but cannot be checked for C from the files, and the check run shows it does not hold: the v2 form with `z` = 3 gives 1.19 to 1.46 events per hour instead of 0.44 to 0.8, with a slightly better `min95` (row C' above).
2. **`FROZEN` in `study.py` still names `cluster_z4_run`** and its comment calls it "the recommended rule". The study note recommends `cluster_z4_run_v2` and says so in its section 13, but the code comment contradicts it.
3. **Drift sensitivity** is quoted as 30 m/s² over the hour and 12 in the last 30 min. That is the drift case at 5.3 s with spread 50 %; the other drift case (3.1 s, 33 %) gives 8 and 5 (`validation_detail.csv`, `drift`, `min95`, `min95_late`).
4. **Reviewer numbers** (study note, sections 6.2 and 6.7) cannot be reproduced from the repository. The rebuild of the growing-fault case agrees in substance (table in [section 6](#6-the-rejected-third-version)); in one of four runs v3 started one event, though not at a fault impact.

## 10. Rebuild the figures

From the repository root, with the project environment (NumPy; system Python suffices for `--csv-only`):

```powershell
$py = "<main checkout>\.venv\Scripts\python.exe"
& $py -B tools/research/impact_threshold/figures.py                 # all eight figures, about 10 s
& $py -B tools/research/impact_threshold/figures.py --csv-only      # only the five figures from the CSVs
& $py -B tools/research/impact_threshold/figures.py --fault-check   # growing fault on seeds 12000 to 12003
& $py -B tools/research/impact_threshold/figures.py --option-c      # option C', a few minutes on all cores
```

The figures are written to [`figures/impact-threshold/`](figures/impact-threshold/). Five read the committed result files; Figures 1, 2 and 6 replay short synthetic runs with the unchanged study code, whose settings are constants at the top of the script.
