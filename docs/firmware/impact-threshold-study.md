# Stage A threshold rule for recurring impacts

[Project overview](../../README.md) · [The same study, explained with figures](impact-threshold-explained.md) · [Baseline v2 design](baseline-v2-design.md) · [Known limit](baseline-v2-design.md#known-limit-recurring-impacts-of-varying-strength) · [Event detection](ereigniserkennung.md) · [Study code](../../tools/research/impact_threshold/study.py) · [Rules](../../tools/research/impact_threshold/rules.py) · [Inputs](../../tools/research/impact_threshold/datasets.md)

**Status, 2026-12-25: finished on 2026-12-18, option B chosen the same day.** Rule B is in the firmware ([port](impact-rule-firmware.md)). This note stays as the dated record; "today" means the firmware of 2026-12-18.

The study looks for a trigger rule that stays quiet on a machine that knocks during normal work and still finds real changes. It replays 1 s window values in Python; no board was used. This page is the full record with every candidate, round and limit. For a first reading take the [illustrated explainer](impact-threshold-explained.md).

## In short

| Question | Stage A, today's rule | Rule B, chosen |
| --- | --- | --- |
| False events with recurring impacts of varying strength | 40 to 143 per hour | **0.015 per hour** (10 in 666 h) |
| Knock recording from the bench, 135 armed windows | 14 events | **0 events** |
| Smallest single impact found on a quiet machine | 0.4 m/s² | 0.4 m/s² |
| Smallest single impact found after impacts of 1 m/s² were learned for 1 h | 1.5 to 3 m/s² | **5 to 20 m/s²** |
| Rare group of harder impacts (1 to 5 %) | 42 to 102 events per hour | **0 to 38 events per hour**, a known limit |

The knock recording is a bench measurement, everything else is synthetic. The runs replay three channels. A node has nine, so its rate of false events can be up to three times as high.

<details>
<summary>All findings with their conditions</summary>

- **Recommendation after the second review:** keep the stage A band and add two things per channel ([section 5](#5-the-recommended-rule)):
  - an **impact cluster line**: windows more than 6 spreads above the center form the impact cluster, its strength is taken as log-normal, and the trigger lies `z` = 4 standard deviations above the cluster median;
  - a **sustained-rise test**, so that a load change is still found under the impact lines.

  This is the rule of the second round, `cluster_z4_run_v2`. It has a known, visible failure: a rare or new group of harder impacts triggers at every impact (below).
- **Not recommended as it stands: the third version** (`cluster_z4_run`). It also lets the lines enclose the third-largest learned value `R` and learns an impact level that recurs three times. The review of it showed that **it learns a growing fault silently**. The end line lies above `R`, so an impact a little harder than `R` is learned as an ordinary window and moves `R` up, with no event and nothing to report. A fault impact once per minute that grew by 2 % per minute to ten times the normal impact gave **0 events in 4 of 4 runs**, and a single impact then needed 50 m/s² to be detected. The rule of the second round gave 35 to 53 events in the same runs, the first at a fault strength of 3.4 to 5.4 m/s². The statement of the earlier version of this note, "three events, then reported", was wrong ([section 6.7](#67-review-of-the-third-version)).
- **This is a trade-off that needs a decision**, not a rule that meets every target. It removes the false events of a learned impact process, it lowers the sensitivity for single impacts while impacts are part of the learned state, and it leaves open how a strength group is handled that the learned set does not hold. [Decision needed](#decision-needed) lists the options with their numbers.
- **False events with recurring impacts** (third confirmation, seeds 900 to 905, synthetic): 10 events in 666 run-hours over 18 combinations of case and mode, 0.015 per hour, at most 0.025 per hour with 95 % confidence, and never more than one event in a run. Stage A gives 40 to 143 events per hour in the same runs. These runs replay three channels; a node has nine, so its rate can be up to three times as high. Both versions of the rule give the same events in these runs.
- **A rare or new group of harder impacts** (1 to 5 % of the impacts, 2 min to 1 h of learning) **is not solved.** The recommended rule gives 0 to 38 events per hour there, without end; 1 h of learning removes them for a group of 5 % and not for 1 or 2 % (13 to 22 per hour). These events are visible. The third version gives at most 3 events per run when the group recurs within the horizon (92 events in 78 runs) and up to 7 per run without end when it comes in bursts further apart than the horizon, and it pays for that with the silent learning above. This case made the rule fail twice and caused both revisions ([sections 6.1 and 6.2](#61-first-round-and-revision)).
- **Heavier tails than log-normal** are not covered: a log-Student-t strength gives 2.33 events per hour with 5 degrees of freedom and 4.67 to 7.83 with 3 (third version: 1.17 to 2.0 and 3.0 to 4.17).
- **Knock recording** (regression case, not an independent confirmation): the window replay gives the device's **14 events** for stage A and **0 events** for both versions of the rule in the 135 armed windows. The three quiet recordings stay at 0 events.
- **Weak single impacts:**
  - In the quiet learned state nothing changes: 0.4 m/s² is detected on the synthetic bench level and on the quiet recordings, with and without the rule.
  - **In the learned impact state the target is not met.** In continuous mode with the default learning time of 1 h and learned impacts of 1 m/s² mean peak, a single impact is detected from **5 m/s²** (spread 33 %), **8 to 12 m/s²** (50 %) and **12 to 20 m/s²** (65 %). Stage A detects 1.5 to 3 m/s² there, with its 61 to 62 false events per hour.
  - It is worse with short learning (continuous mode, 2 min: 5 to 30 m/s²), with rare impacts (one per minute: 20 m/s² after 1 h of learning, more than 50 m/s² after 10 min, stage A 0.8 m/s²) and in fixed mode with 2 min of learning (8 to more than 50 m/s²).
- **Load change and steady vibration:** a level rise of ×1.3 to ×2 under an impact process was found in every run by the sustained-rise test. A lasting rise then gives one event after another until an adoption, as with stage A. Steady vibration gives the same events as stage A, because the rule is inactive without a cluster.
- **Limits:** a rare or new group of harder impacts (above), an impact in most windows (every 1.5 s: the rule equals stage A with 8.83 events per hour; `quantile 99.9` with `k` 10 gave none), heavy tails, and the sensitivity above ([section 7](#7-limits-and-assumptions)).
- **Node:** no additional learned data, about 0.6 KiB of state, five more rank queries per channel and recomputation, all answered by the existing hybrid learned set. Lines from hourly histograms differed by at most 1.0 % from exact ones over a 4 h horizon, in one run per scenario.
- **History:** the rule was frozen three times. The first rule failed the first confirmation. The second passed the second confirmation and failed the review of it with rare hard groups. The third passed the third confirmation and failed the review of it with the silent learning. The recommendation goes back to the second rule with its known failure, because that failure produces events and the third one hides a fault. This choice was made after all results were seen. It is a judgment, not a confirmed result, and no further confirmation was run for it.
- **Only assumed:** log-normal impact strengths, a Gaussian background, the pulse model of the generator, and CPU time. The only real impact data are 4 min of hand knocks. [Section 11](#11-measurement-protocol-for-new-recordings) lists the recordings that must follow; A4 and A7 are the cases for a new strength group and a growing fault.

</details>

## Decision needed

> **Decided on 2026-12-18 (owner):** option B is the default, because the target application is slowly developing damage. The rule and its parameters (rule choice, `z`, the run test) must stay configurable, for example per preset, so a node can switch to A, C' or D for applications where single impacts matter. Questions 3 and 4 below stay open.

The table and the questions below are the basis of that decision. All numbers are from the third confirmation, continuous mode, impacts of 1 m/s² mean peak every 3 to 8.4 s, cases `regular` and `jitter`. `min95` is the smallest single impact detected in 95 % of the probes, for spreads of 33 / 50 / 65 %. Both versions of the rule give the numbers of row B in these cases. Row C was measured with the rejected third version at `z` = 3 (`cluster_z3_run`); the recommended rule at `z` = 3 gives 1.19 to 1.24 false events per hour with 1 h of learning and `min95` of 3 / 5 / 8 m/s², see [option C' in the explainer](impact-threshold-explained.md#8-the-decision-options-a-to-d).

| Option | False events per hour, 1 h learning | False events per hour, 2 min learning | `min95` in m/s², 1 h learning | `min95` in m/s², 2 min learning |
| --- | ---: | ---: | ---: | ---: |
| A. Stage A as today | 61 to 62 | 139.5 to 142.0 | 1.5 to 2 / 2 to 3 / 2 to 3 | 1.5 to 2 / 1.5 to 2 / 1.5 to 3 |
| **B. Recommended rule, `z` = 4 (chosen)** | 0 to 0.06 | 0 to 0.04 | 5 / 8 to 12 / 12 to 20 | 5 to 8 / 12 to 20 / 20 to 30 |
| C. Third version, `z` = 3 (see note above) | 0.44 to 0.56 | 0.5 to 0.8 | 3 to 5 / 5 to 8 / 8 to 12 | 3 to 5 / 5 to 8 / 8 to 12 |
| D. Settings only: `quantile 99.9`, `k` 10 | 6.87 to 7.3 | 38.63 to 40.39 | 3 / 3 to 5 / 5 | 2 to 3 / 3 to 5 / 3 to 5 |

1. **Is the lower sensitivity in the learned impact state acceptable?** With B a single impact must be 5 to 20 times the mean learned impact. No amplitude line can do better without false events, because a single impact of the size of the learned ones looks like a learned window. If it is not acceptable, the alternatives are A (an event at every harder impact) or a rule that uses time (question 4).
2. **`z` = 4 or 3?** C detects impacts about a third smaller, one step of the probe grid, and costs about one event every two hours instead of at most one in 17 h.
3. **How is a strength group handled that the learned set does not hold?** This is open. Learning such a group changes [rule 5 of the design's learning rules](baseline-v2-design.md#5-learning-rules), by which short, isolated events expire without being learned. The owner of the design has to decide it.
   - **Not learned** (recommended for now, `cluster_z4_run_v2`): every impact of the group is an event, without end. Round 3 gave 0 to 38 events per hour for a group of 1 to 5 % of the impacts. A healthy machine with rare harder impacts stays noisy, and a developing fault stays visible.
   - **Learned after three events** (third version, `cluster_z4_run`): at most 3 events per run when the group recurs within the horizon. But a fault that grows in small steps is learned without any event, a learned group lowers the detection of single impacts to 12 to more than 50 m/s², and a healthy process triggers the learning about 0.7 times per hour, so a notice per learning would not single out a fault ([section 6.7](#67-review-of-the-third-version)). The reference of the design does not protect here: it stores `center`, `spread`, `lo` and `hi`, and these did not move while a fault of ten times the normal impact was learned.
   - **Learned with a guard** (open work, not implemented, not tested): freeze `R` at arming, or cap its growth per horizon against the reference, or report every rise of `R` by more than a set share. A guard also needs an impact-level health value, for example the cluster median or `R` against their values at the reference. This needs a new confirmation round with growing faults among its cases.
4. **Gap gate later?** For regular processes the [gap gate](#optional-gap-gate) gives the quiet sensitivity back to the windows between the beats: 50 % of the windows at a period of 5 s, 71 % at 8 s, none at 3 s, about a third with hand-like jitter at 8.4 s, and 89 to 96 % with an impact every 20 or 60 s. It cost 11 events against 1 in the case `loud`. It needs recordings of a real regular process first.
5. **Dense impacts.** When most windows hold an impact, B does nothing. D gave no event there and is available today.

**Recommendation:** B in the form of the second round, that is question 3 answered with "not learned" and the events of a rare or new hard group accepted as a documented limit. D documented as the setting for machines with an impact in most windows. Question 4 after the recordings of [section 11](#11-measurement-protocol-for-new-recordings). The guarded learning of question 3 is a follow-up study; no learning of impact levels should go into the firmware before it passed one.

## 1. Problem and targets

Stage A learns recurring impacts only when they have nearly the same strength. In the bench check of 2026-12-16 a person knocked every 3 s, and the node started 14 events in 2 min after learning. The trigger is `hi + k × spread` with `hi` = Q99 of all windows and `spread` from the MAD of all windows. `hi` lies among the strongest learned knocks, and the spread describes the quiet windows, so every knock that is a little harder than the learned ones triggers.

Targets of this study:

1. **False events per hour in the learned state**, with a recurring impact process of varying strength. Limit for the choice: at most 0.1 events per hour in each case.
2. **Smallest single impact that is still detected**, in the quiet learned state and after impacts were learned.
3. A **load change** and **steady vibration** must behave as with stage A: a level step is found, and steady vibration gives no additional events.
4. The rule must work on the [hybrid learned set](../research/hybrid-lernset.md): 3,600 exact values, then hourly histograms.

## 2. Method

### Replay model

[`rules.replay`](../../tools/research/impact_threshold/rules.py) follows the stage A monitor at window level:

- Every window is learned until the learning time is reached. The band applies two windows after its request, so the first armed window is `learn + 1`, as in the recordings.
- Armed, continuous mode: a channel learns a value inside its end line. The band is recomputed after every 10 learned windows from the last 3,600 learned values per channel. Fixed mode stops learning at arming.
- An event starts when a channel exceeds its trigger. It ends after 2 windows in a row inside all end lines or after 30 windows. Event windows are not learned and the band is held.
- With the third version (`cluster_z4_run`), values above the impact end line are kept as pending and learned when three of them lie within the horizon ([section 5](#recurring-impact-levels-are-learned)).
- Floors are the firmware defaults: 0.1 m/s² RMS, 0.5 m/s² peak, kurtosis 6.

**Not modelled:** drop triggers, the 100 ms fast path and stage B adoption. The fast path compares chunk peaks with the peak trigger, so the peak channel of the replay stands in for it. The check against the real knock recording in [section 6](#64-recordings) shows that this is close enough: the replay gives the 14 events of the device.

### Synthetic windows

[`datasets.synthetic`](../../tools/research/impact_threshold/datasets.py) produces one row of RMS, peak and kurtosis per second. [Inputs](../../tools/research/impact_threshold/datasets.md#options-used-by-the-study) describes it. In short:

- **Background:** window statistics of Gaussian noise, scaled to the quiet bench (0.05 m/s² RMS at level 1). Levels 10 and 100 lie above the floors. A slow 47 s swing of ±8 % and a level step of ×2 are options.
- **Impacts:** mean peak 1 m/s² with a coefficient of variation of 0.33, 0.5 or 0.65, the range reported for the knock check. Exact periods of 3, 5 and 8 s, or timed impacts with periods of 3.1, 5.3 and 8.4 s and 0.15 s jitter that drift through the windows as hand knocks do.
- **Single impact probe:** every 7th armed window without an impact and without an event is judged a second time with an added impact of 0.1 to 50 m/s² peak ([`strike`](../../tools/research/impact_threshold/datasets.md#synthetic-assumptions)). The replay itself does not change. `min95` is the smallest amplitude from which at least 95 % of the probes trigger, also for every larger amplitude. The amplitude grid has steps of about 1.5, so `min95` is a grid value.

Each run has the learning time plus 3,600 armed windows, so the armed exposure of a run is one hour. `min95` covers that whole hour; the result files also hold `min95_late` for its last 30 min.

### Selection and confirmation

| Step | Data | Use |
| --- | --- | --- |
| Selection | Seeds 0 to 3 of the first seven cases in the next table | Compare all candidates, choose the rule and its defaults |
| Confirmation, round 1 | Seeds 500 to 505, plus the cases `mix`, `dense` 1.5 s and 2.4 s, `sparse` and `loud` that the selection never saw | Test the frozen rule. It failed in `mix`, and the rule was revised ([section 6.1](#61-first-round-and-revision)) |
| Confirmation, round 2 | Seeds 700 to 705, plus the cases `mix3` and `uniform`, added after the revision | Test the revised rule. It passed, and the review then found the same failure with a rarer hard group. The rule was revised again ([section 6.2](#62-second-round-review-and-second-revision)) |
| Development of the second revision | Seeds 9100 to 9105: the reviewer's cases, then one run of the round 3 cases | Find the revision. Nothing was changed after that run. The run is not logged in `runs.csv`, so this cannot be verified |
| Confirmation, round 3 | Seeds 900 to 905, plus rare hard groups, heavy tails, drift, smaller steps and the default learning time of 1 h | Test the third version ([section 6.3](#63-third-round)). It passed, and the review then found the silent learning ([section 6.7](#67-review-of-the-third-version)) |
| Review of round 3 | The reviewer's cases on seeds 12000 to 12003 and 12100 to 12103: growing faults, bursts, a group that appears after learning | Not part of the result files. The numbers of [section 6.7](#67-review-of-the-third-version) are copied from the reviewer's runs |
| Recordings | Three quiet bench recordings and the knock recording | Quiet recordings confirm the quiet state only. The knock recording motivated the problem, so it is a **regression case only** |

From round 3 on, every run appends its time and the hashes of `rules.py`, `datasets.py` and `study.py` to `runs.csv`, so the code that wrote each result file can be checked. Round 3 ran first. The selection and the rounds 1 and 2 were then repeated with the same code to add the columns of the final rule. Their earlier rules are kept in the code as `cluster_z4_run_v1` and `cluster_z4_run_v2` and give the numbers of their time. For rounds 1 and 2 the order of freezing is documented in this text only. The freezing of the third version before round 3 is documented in this text only as well, because the development run on seeds 9100 to 9105 was not logged.

The hashes are the first 16 hex digits of the SHA-256 of the three files with LF line endings, as they were on disk. `.gitattributes` does not pin `*.py` to LF, so a Windows clone with `core.autocrlf=true` holds CRLF copies with other hashes. Check against the stored content instead, in Git Bash from the repository root:

```sh
for f in rules datasets study; do git show HEAD:tools/research/impact_threshold/$f.py | sha256sum | cut -c1-16; done
```

Expected for the result files of this note: `ce3821e48c721174`, `ca1ac4b889ff3c54`, `0480af4bc7940bf6`. `tr -d '\r' < file | sha256sum` gives the same for a working copy.

| Case | Content | Runs per seed |
| --- | --- | --- |
| `steady` | No impacts. Levels 1, 10 and 100, each with and without swing | 6 |
| `regular` | Impacts exactly every 3, 5 or 8 s, three spreads. Four settings: continuous or fixed mode, 120 s or 600 s of learning. Round 3 adds continuous mode with 3,600 s, the firmware default | 36 (45) |
| `jitter` | Timed impacts (3.1, 5.3, 8.4 s, jitter 0.15 s), three spreads, continuous and fixed mode, 120 s. Round 3 adds 3,600 s | 18 (27) |
| `slip` | As `regular`, and after 20 min armed every impact comes one window late | 9 |
| `gamma` | Gamma-distributed peaks instead of log-normal ones | 3 |
| `dense` | An impact every 2 s with jitter (selection). Confirmation adds 1.5 s and 2.4 s, round 3 also 1.5 s with 3,600 s of learning | 1 (3, 4) |
| `load` | Level step ×2 in the middle of the run, at levels 2 and 10, with and without impacts. Events are counted before the step; the step counts as found when an event starts within 6 windows | 4 |
| `mix` | From round 1: 70 % soft and 30 % hard impacts of two fixed sizes, spread 0.65, timed | 3 |
| `sparse` | From round 1: an impact every 20 or 60 s, 600 s of learning. Round 3 adds 3,600 s | 2 (4) |
| `loud` | From round 1: level 10 with impacts of 20 m/s² mean peak. Round 3 adds 3,600 s at a period of 3 s | 9 (12) |
| `mix3` | From round 2: three sizes with 50 %, 38 % and 12 %, spread 0.65, timed | 3 |
| `uniform` | From round 2: uniformly distributed peaks, spread 0.5, timed | 3 |
| `hard1`, `hard2`, `hard5` | Round 3, the reviewer's case: impacts of one fixed size every 3.1 s, of which 1, 2 or 5 % are three times as hard. 120, 600 and 3,600 s of learning | 9 |
| `hard2v`, `hard5far` | Round 3: the same on impacts with a spread of 33 %: 2 % four times as hard at 3.1 s, and 5 % eight times as hard at 8.4 s. 600 and 3,600 s | 4 |
| `logt5`, `logt3` | Round 3: log strength from a Student t distribution with 5 or 3 degrees of freedom, spread 0.5, 3.1 s. 120 and 3,600 s | 4 |
| `drift` | Round 3: the impact strength swings by ±30 % in 10 min (spread 0.33, 3.1 s) or ±50 % in 15 min (spread 0.5, 5.3 s) | 2 |
| `step` | Round 3: level 2 with impacts every 3.1 s and a rise of ×1.3 or ×1.5, a rise of ×2 with impacts every 8.4 s, and a rise, a fall and a second rise of ×2 | 4 |

Every scenario has its own seeds, so its runs are independent of the other scenarios.

## 3. Candidates

All candidates keep the stage A drop side and change only the rise lines. `center`, `spread` and `hi` are the stage A statistics of the channel.

| Name | Rule |
| --- | --- |
| `stage_a` | Today: `hi` = Q99, `k` = 3 |
| `q999_k10` | Higher quantile and wider margin: `hi` = Q99.9, `k` = 10. The setting that gave no event in the [after-the-fact replay](baseline-v2-design.md#known-limit-recurring-impacts-of-varying-strength) with kurtosis off |
| `tail2` | Spread of the upper edge: margin `3 × spread + 2 × (Q95 − Q80)` when `Q80 − center > 6 × spread`. The pilot rule proposed by the replay on the stage A threshold branch, commit `0e28c78` ([document](../research/stage-a-threshold.md)) |
| `gpd` | Extreme value model: generalised Pareto fit to the excesses over Q90 (method of moments), trigger at the level expected in 1 of 10,000 windows |
| `cluster_*` | Statistic of the impact process: the windows more than 6 spreads above the center form the impact cluster. The impact strength is taken as log-normal and the trigger lies `z` standard deviations above the cluster median. Variants: `z` 3, 3.5, 4, 5; `raw` and `excess` fit the value or the part above the center for every feature; `v1` takes the spread from one quantile only (first frozen rule); `v2` takes the larger of two (second frozen rule) |
| `*_run` | Adds the sustained-rise test: a channel that stays above its quiet-body trigger for longer than it ever did while learning triggers as well |
| `cluster_z4_run`, `cluster_z3_run` | The third version and its variant with `z` = 3: as `v2`, with lines that enclose every level that recurred and with learning of recurring impact levels |
| `gap_*` | Combination with a rhythm: the gaps between impact windows are learned. An impact window at an unexpected time is judged against the quiet-body trigger. `tol1` accepts gaps one window shorter or longer. Both variants bridge two missed impacts and build on `v2` |

The firmware's own [impact rhythm mode](ereigniserkennung.md#8-optional-impact-rhythm-mode) works on samples, needs an operator to confirm a good run and replaces the peak and kurtosis triggers. The `gap` candidates are the automatic, window-level counterpart inside the band.

## 4. Selection

Seeds 0 to 3, `selection.csv`. The tables come from the final code, so they also show the two later rules `cluster_z4_run_v2` and `cluster_z4_run` and the variant `cluster_z3_run`. At the time of the choice the candidate was `cluster_z4_run_v1`.

**False events per hour in the learned state.** `cont` = continuous mode, `fixed` = fixed mode, the number is the learning time in s. Each column has 36 run-hours, `gamma` 12 and `dense` 4.

| Rule | regular cont120 | regular fixed120 | regular cont600 | regular fixed600 | jitter cont120 | jitter fixed120 | slip cont120 | gamma cont120 | dense cont120 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `stage_a` | 148.36 | 68.75 | 84.89 | 37.78 | 142.58 | 69.22 | 144.61 | 120.17 | 157.0 |
| `q999_k10` | 51.17 | 34.44 | 13.72 | 7.89 | 33.08 | 30.31 | 42.72 | 22.0 | 28.5 |
| `tail2` | 100.33 | 45.19 | 60.03 | 23.28 | 98.58 | 49.53 | 96.47 | 88.5 | 9.25 |
| `gpd` | 22.83 | 12.75 | 5.81 | 2.31 | 16.06 | 8.25 | 20.86 | 11.42 | 8.75 |
| `cluster_raw_z4` | 0.33 | 0.19 | 0.42 | 0.14 | 0.25 | 0.03 | 0.31 | 0.0 | 0.0 |
| `cluster_excess_z4` | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| `cluster_z3` | 1.22 | 1.25 | 1.47 | 0.39 | 1.22 | 0.33 | 1.33 | 0.25 | 3.25 |
| `cluster_z35` | 0.14 | 0.11 | 0.14 | 0.06 | 0.08 | 0.06 | 0.06 | 0.0 | 0.25 |
| `cluster_z4` | 0.0 | 0.0 | 0.0 | 0.0 | 0.03 | 0.0 | 0.0 | 0.0 | 0.0 |
| `cluster_z5` | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| `cluster_z4_run_v1` | 0.0 | 0.06 | 0.03 | 0.0 | 0.03 | 0.03 | 0.03 | 0.0 | 0.25 |
| `cluster_z4_run_v2` | 0.0 | 0.0 | 0.0 | 0.0 | 0.03 | 0.0 | 0.0 | 0.0 | 0.0 |
| **`cluster_z4_run`** | **0.0** | **0.0** | **0.0** | **0.0** | **0.03** | **0.0** | **0.0** | **0.0** | **0.0** |
| `cluster_z3_run` | 0.69 | 1.25 | 0.69 | 0.39 | 0.67 | 0.33 | 0.56 | 0.17 | 1.0 |
| `gap_z4_run` | 0.0 | 0.0 | 0.0 | 0.0 | 0.53 | 0.5 | 0.94 | 0.0 | 16.0 |
| `gap_z4_tol1_run` | 0.0 | 0.0 | 0.0 | 0.0 | 0.03 | 0.0 | 0.0 | 0.0 | 0.0 |

**Smallest single impact detected in 95 % of the probes** (`min95`, m/s², pooled over periods and spreads), the load step and the steady case:

| Rule | regular cont120 | regular cont600 | jitter cont120 | regular fixed120 | Share of probes found at 0.5 m/s², regular / jitter | Load step found | Events per hour before the step | Steady, events per hour |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `stage_a` | 2 | 3 | 2 | 3 | 0 / 0 | 16/16 | 37.26 | 0.88 |
| `q999_k10` | 3 | 5 | 5 | 5 | 0 / 0 | 16/16 | 11.13 | 0.0 |
| `tail2` | 5 | 5 | 5 | 5 | 0 / 0 | 16/16 | 24.45 | 0.88 |
| `gpd` | 5 | 8 | 5 | 8 | 0 / 0 | 16/16 | 6.08 | 0.79 |
| `cluster_raw_z4` | 8 | 8 | 8 | 30 | 0 / 0 | 15/16 | 1.94 | 0.88 |
| `cluster_excess_z4` | 30 | 20 | 30 | >50 | 0 / 0 | 12/16 | 1.94 | 0.88 |
| `cluster_z3` | 8 | 8 | 8 | 20 | 0 / 0 | 16/16 | 2.85 | 0.88 |
| `cluster_z35` | 12 | 8 | 12 | 50 | 0 / 0 | 12/16 | 1.94 | 0.88 |
| `cluster_z4` | 20 | 12 | 20 | >50 | 0 / 0 | 12/16 | 1.94 | 0.88 |
| `cluster_z5` | 50 | 30 | 50 | >50 | 0 / 0 | 12/16 | 1.94 | 0.88 |
| `cluster_z4_run_v1` | 20 | 12 | 20 | >50 | 0 / 0 | 16/16 | 1.94 | 0.88 |
| `cluster_z4_run_v2` | 20 | 12 | 20 | >50 | 0 / 0 | 16/16 | 1.94 | 0.88 |
| **`cluster_z4_run`** | 20 | 12 | 20 | >50 | 0 / 0 | 16/16 | 1.94 | 0.88 |
| `cluster_z3_run` | 8 | 8 | 8 | 20 | 0 / 0 | 16/16 | 2.2 | 0.88 |
| `gap_z4_run` | 0.4 | 0.4 | 20 | 0.4 | 1 / 0.33 | 16/16 | 1.94 | 0.88 |
| `gap_z4_tol1_run` | 12 | 12 | 20 | >50 | 0.44 / 0.12 | 16/16 | 1.94 | 0.88 |

What the selection shows:

- **A higher quantile, a wider `k`, the Q80 to Q95 width and the Pareto fit do not solve it.** They leave 2 to 100 events per hour. `q999_k10`, the setting that was silent on the knock recording with kurtosis off, keeps 8 to 51 per hour. `tail2` needs impacts in more than 20 % of the windows for its gate and loses its effect at periods longer than about 5 s.
- **The impact cluster does.** With `z` = 4 it stays at or below 0.03 events per hour in every case. `z` = 3 (`cluster_z3`) gives 0.25 to 3.25 per hour, `z` = 3.5 gives up to 0.25 and misses the limit of 0.1 in four columns, `z` = 5 is silent but needs 30 to 50 m/s² for a single impact.
- **What is fitted matters.** Fitting the raw value for every feature (`cluster_raw_z4`) leaves up to 0.42 events per hour, all of them from RMS, whose log is not normal near the background. Fitting the excess over the center for every feature (`cluster_excess_z4`) is silent but less sensitive (30 against 20 m/s²). The chosen mix, excess energy for RMS and the raw value for peak and kurtosis, has neither problem.
- **Without the sustained-rise test the load step is missed** in 4 of 16 runs: the four runs at level 2 with an impact process, where the impact lines lie above the new level.
- **The gate on exact gaps is too strict.** `gap_z4_run` gives back the full quiet sensitivity between regular beats (0.4 m/s²), but costs 0.5 events per hour with jitter, one event per slip and 16 per hour with dense impacts. With one window of tolerance it adds no event in the selection and still returns 44 % of the windows between regular beats and 12 % with jitter.
- **The steady case is not touched.** Without a cluster all cluster rules are stage A. Stage A itself gives 0.88 events per hour there; [section 6.6](#66-load-change-and-steady-vibration) looks at that.

**Choice:** `cluster_z4_run_v1`. It stayed at or below 0.1 events per hour in all cases with impacts in continuous mode, did not add events in the steady case and found every load step. One exception was accepted knowingly: 1 event in the 4 h of `dense` (0.25 per hour). By the stated criterion alone, the gap gate with tolerance (`gap_z4_tol1_run`) would have been chosen: it had no more events and was more sensitive between regular beats. It was set aside by two added judgments, the simpler rule and the doubt that a real process is as regular as the synthetic cases. The later rounds support that: in the case `loud` the gap gate gave more events than the plain rule ([section 6.3](#63-third-round)).

**Sensitivity by spread** of the rule of the second round, which gives the same lines as the third version in these cases (`selection_detail.csv`, `min95` in m/s² for periods of 3 / 5 / 8 s, mean impact peak 1 m/s²):

| Spread of the impact peaks | Stage A, 2 min learning | Rule, 2 min learning | Rule, 10 min learning | Line for a large cluster (computed) |
| --- | ---: | ---: | ---: | ---: |
| 33 % | 2 / 1.5 / 1.5 | 5 / 5 / 8 | 5 / 5 / 5 | 3.4 |
| 50 % | 3 / 2 / 1.5 | 12 / 12 / 12 | 8 / 12 / 12 | 5.9 |
| 65 % | 3 / 2 / 1.5 | 20 / 30 / 30 | 12 / 12 / 20 | 9.0 |

The last column is the peak line for a log-normal strength once the cluster is large: `median × exp(4 × sigma)`. The simulated values lie above it because the cluster is still small in the first minutes (`z_n`), because the larger of two spread estimates is used, and because `min95` is a grid value that 95 % of the probes over the whole hour must reach.

## 5. The recommended rule

The recommended rule adds two things to stage A, per channel: the impact cluster line and the sustained-rise test. Everything else stays: `center`, `spread`, `lo`, `hi`, the drop lines, the learning rules, the floors and the fast path. It is `cluster_z4_run_v2` in the study code.

The third version (`cluster_z4_run`, the constant `FROZEN` of `study.py`) adds two more parts: the anchor `R` and the learning of recurring impact levels. They are described here because the code and the result files hold them. **They are not recommended as they stand** ([section 6.7](#67-review-of-the-third-version)).

### Impact cluster

```text
split   = center + 6 × spread
n       = learned values above split            share = n / size of the learned set
active  = n ≥ 8 and share ≥ 1 − q               (q = trigger quantile, default 0.99)

A  = quantile(1 − share / 2)                    median of the cluster
B  = quantile(1 − 0.1587 × share)               its +1 sigma quantile
C  = quantile(1 − 0.02275 × share)              its +2 sigma quantile
f(x) = x² − center²  for RMS,  f(x) = x  for peak and kurtosis
sigma  = max( ln(f(B) / f(A)),  ln(f(C) / f(A)) / 2 )
z_n    = z × (1 + (z² + 1) / n)                 z = 4 by default

impact trigger = f⁻¹( f(A) × exp(z_n × sigma) )
impact end     = f⁻¹( f(A) × exp(0.75 × z_n × sigma) )

--- third version only, not recommended as it stands ---
R  = third-largest learned value               the level that recurred
g  = ln(f(R) / f(A))                            at least 0
impact trigger = at least f⁻¹( f(A) × exp(1.25 × g) )
impact end     = at least f⁻¹( f(A) × exp(1.125 × g) )
--- end of the third version's part ---

trigger = max(stage A trigger, impact trigger)
end     = max(stage A end, impact end)

body hi      = quantile(q × (1 − share))        Q99 of the windows below the split
body trigger = max(body hi + k × spread, floor)
body end     = max(body hi + k/2 × spread, 0.8 × floor)
```

Reading:

- **The cluster** is the set of windows that stand clearly above the normal level. Without at least 8 such windows, or when they are rarer than `1 − q` of the windows, the channel keeps the stage A lines. Rare impacts therefore still trigger, as the design says for patterns rarer than 1 % of the windows.
- **The spread of the impacts** comes from the upper half of the cluster only, so weak impacts that merge into the background do not widen it. The second estimate from the +2 sigma quantile covers a minority of much harder impacts ([section 6.1](#61-first-round-and-revision)).
- **`f`** states what is taken as log-normal. An impact adds its energy to the background, so the RMS line is computed on the excess energy. The peak of a window with an impact is the impact itself. In the generator kurtosis saturates for strong impacts, which makes its fit cautious there. That is a property of the generator's fixed pulse length: on the real knock recording kurtosis started 12 of the 14 stage A events.
- **`z_n`** widens the margin while the cluster is small and the spread poorly known. With 24 impacts it is 1.7 × `z`, with 100 impacts 1.17 × `z`, with 1,000 impacts 1.02 × `z`.
- **The end line** at 75 % of the margin keeps nearly all learned impacts inside it. An end line at half the margin would cut off the top 2 % of the impacts and let the spread shrink.
- **`R`** (third version only) makes the lines enclose every level that occurred at least three times in the learned set, however rare it is. The quantiles `B` and `C` cannot see a group below about 2 % of the impacts. The trigger lies 25 % and the end line 12.5 % of the log distance beyond `R`, so such a group stays inside the end line and keeps being learned. One or two outliers during learning change nothing. For log-normal strengths `R` rarely sets the line: with 1,200 impacts it lies near 2.9 standard deviations, which gives 3.6 against `z` = 4. **This margin is also what makes the third version a ratchet:** a value between `R` and the end line is learned as an ordinary window, joins the three largest learned values and moves `R` and both lines up ([section 6.7](#67-review-of-the-third-version)).

### Recurring impact levels are learned

**Third version only, not recommended as it stands.** It changes rule 5 of the design's [learning rules](baseline-v2-design.md#5-learning-rules), by which short, isolated events expire without being learned.

In continuous mode a value above the end line is never learned. A strength group that was not in the learned set at arming would therefore trigger without end, and the line could not recover. This happened twice in the study ([sections 6.1 and 6.2](#61-first-round-and-revision)). This part of the rule closes that trap:

```text
pending:  value of a channel with an active cluster above its impact end line,
          in a window outside a running event              kept with its time, per channel
learn:    3 pending values of a channel younger than the horizon
          → all three go into the learned set, the band is recomputed
```

- The first window of an event counts, the following windows of the event do not. A lasting rise therefore cannot enter this way; the sustained-rise test and the adoption rule of the design handle it.
- After three events `R` is the new level and the lines enclose it. The earlier wording of this note, that a new recurring impact level costs three events and is then reported, **holds only for a level that appears at its full size**. A level that grows in steps smaller than the anchor margin is learned window by window, with no event and no pending value ([section 6.7](#67-review-of-the-third-version)). It is also not the count form of the design's [adoption rule](baseline-v2-design.md#5-learning-rules): that rule needs a majority of the windows of 10 min or three events of full length, and rule 5 lets short events expire. And the replay does not count or report a learning; the notice was only proposed.
- Fixed mode has no pending values, as in the design. A new level triggers every time there.
- Without an active cluster on the channel nothing is pending. Rare impacts on a quiet machine stay events.

### Sustained rise

The impact lines lie far above the quiet windows, so a lasting rise of the level between the impacts would no longer trigger. The second part restores that:

```text
run      = windows in a row with value > body trigger            per channel, every window
longest  = longest run that ended without an event               learned
sustained rise:  cluster active and run ≥ longest + 2            starts an event
```

An event started by a sustained rise ends when its channel is back inside the body end line for `post` windows, or at `max`. While the cluster is inactive the body lines equal the stage A lines and the test never fires.

### Defaults

| Value | Default | Meaning |
| --- | --- | --- |
| `z` | 4 | Margin above the cluster median in standard deviations of the log strength. Setting, 2 to 8, or off |
| Gate | 6 spreads | Distance of the split from the center. Constant |
| Smallest cluster | 8 windows and `1 − q` of the set | Constant |
| End share | 0.75 | Constant |
| Run margin | 2 windows | Constant |
| Recurrence | 3 values within the horizon | Number of pending impact values that are learned together, and the rank of `R`. Third version only; not part of the recommendation |
| Anchor margin | 25 % (trigger) and 12.5 % (end) of the log distance to `R` | Third version only; not part of the recommendation |
| `q`, `k`, floors | 0.99, 3, 0.1 / 0.5 / 6 | Unchanged |

### Optional: gap gate

The candidate `gap_z4_tol1_run` adds one node-wide table of the gaps between impact windows (1 to 63 windows). A gap counts as usual when it has at least 5 % of the observed gaps and at least 3 observations. A window is **expected** when an impact window lies a usual gap, or two or three times that gap, before it, give or take one window. Expected windows use the impact lines, all other windows the body lines. It was studied on the rule of the second round, which is the recommended one.

It returns the quiet sensitivity to the windows between the beats. In round 3 the share of probes found at 0.5 m/s² was 0 % at a period of 3 s, 50 % at 5 s and 71 % at 8 s with exact periods, 30 to 36 % with jitter at 8.4 s and none at 3.1 and 5.3 s, and 89 to 96 % with an impact every 20 or 60 s. It added no event in the selection. In the case `loud` it gave more events than the plain rule in both later rounds (11 against 1 in round 3). It is **not part of the recommendation** yet, because its benefit depends on how regular the process is at a resolution of 1 s, and the only real impact recording is 4 min of hand knocks. Decide after recordings of a machine with a regular impact ([section 11](#11-measurement-protocol-for-new-recordings)).

## 6. Confirmation

The tables give events per hour and, where there were events, their number and the largest count of one run in brackets. The rule that was frozen for the round is bold.

### 6.1 First round and revision

The first frozen rule (`cluster_z4_run_v1`) took the spread of the impacts from one quantile pair, the cluster median and its +1 sigma quantile. Round 1 (`validation_round1.csv`, seeds 500 to 505):

| Case | Mode | Hours | `stage_a` | **`cluster_z4_run_v1`** | `cluster_z4_run_v2` |
| --- | --- | ---: | ---: | ---: | ---: |
| `steady` | cont120 | 36.0 | 0.81 (29, 5) | **0.81 (29, 5)** | 0.81 (29, 5) |
| `regular` | cont120 | 54.0 | 145.13 (7837, 282) | **0.07 (4, 1)** | 0.04 (2, 1) |
| `regular` | fixed120 | 54.0 | 60.91 (3289, 192) | **0.04 (2, 1)** | 0 |
| `regular` | cont600 | 54.0 | 82.7 (4466, 119) | **0** | 0 |
| `regular` | fixed600 | 54.0 | 42.96 (2320, 74) | **0.06 (3, 1)** | 0 |
| `jitter` | cont120 | 54.0 | 147.65 (7973, 254) | **0** | 0 |
| `jitter` | fixed120 | 54.0 | 64.02 (3457, 199) | **0.11 (6, 4)** | 0.02 (1, 1) |
| `slip` | cont120 | 54.0 | 141.76 (7655, 322) | **0** | 0 |
| `gamma` | cont120 | 18.0 | 134.22 (2416, 219) | **0** | 0 |
| `dense` | cont120 | 18.0 | 89.72 (1615, 174) | **3.11 (56, 12)** | 2.94 (53, 12) |
| `load` | cont120 | 11.6 | 33.73 (391, 99) | **2.42 (28, 7)** | 2.42 (28, 7) |
| `mix` | cont120 | 18.0 | 137.28 (2471, 214) | **29.17 (525, 202)** | 0 |
| `sparse` | cont600 | 12.0 | 69.75 (837, 100) | **0** | 0 |
| `loud` | cont120 | 54.0 | 140.09 (7565, 215) | **0.06 (3, 3)** | 0 |

**The frozen rule failed in `mix`** with 29.17 events per hour (525 events, 202 in one run). There 30 % of the impacts are hard and 70 % soft. In runs whose learned set held fewer than about 16 % hard impacts, the +1 sigma quantile lay among the soft ones. The spread came out near zero, the line sat just above the soft impacts, and every hard impact triggered. In continuous mode such a state did not heal, because a value above the end line was never learned.

**First revision (`cluster_z4_run_v2`):** the spread is the larger of two estimates, from the +1 sigma and from the +2 sigma quantile of the cluster (`C` in [section 5](#5-the-recommended-rule)). The last column above shows that rule on the round 1 seeds. Those numbers are **not independent**, because the revision was made on them.

### 6.2 Second round, review and second revision

Round 2 (`validation_round2.csv`, seeds 700 to 705) repeated all cases on new seeds and added `mix3` (three strength groups, the hardest 12 %) and `uniform`:

| Case | Mode | Hours | `stage_a` | `q999_k10` | `tail2` | `cluster_z4_run_v1` | **`cluster_z4_run_v2`** | `gap_z4_tol1_run` |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `steady` | cont120 | 36.0 | 0.67 (24, 3) | 0 | 0.67 (24, 3) | 0.67 (24, 3) | **0.67 (24, 3)** | 0.67 (24, 3) |
| `regular` | cont120 | 54.0 | 151.2 (8165, 285) | 43.72 (2361, 170) | 100.44 (5424, 260) | 0.09 (5, 1) | **0.04 (2, 1)** | 0.04 (2, 1) |
| `regular` | fixed120 | 54.0 | 55.46 (2995, 153) | 26.04 (1406, 92) | 31.76 (1715, 100) | 0.13 (7, 6) | **0** | 0 |
| `regular` | cont600 | 54.0 | 82.5 (4455, 127) | 12.48 (674, 30) | 58.2 (3143, 119) | 0 | **0** | 0 |
| `regular` | fixed600 | 54.0 | 41.8 (2257, 67) | 8.56 (462, 34) | 26.57 (1435, 60) | 0.02 (1, 1) | **0** | 0 |
| `jitter` | cont120 | 54.0 | 133.33 (7200, 197) | 33.65 (1817, 84) | 92.15 (4976, 195) | 0.04 (2, 1) | **0.02 (1, 1)** | 0.02 (1, 1) |
| `jitter` | fixed120 | 54.0 | 75.54 (4079, 181) | 33.07 (1786, 111) | 56.96 (3076, 181) | 0.07 (4, 2) | **0.02 (1, 1)** | 0.02 (1, 1) |
| `slip` | cont120 | 54.0 | 130.81 (7064, 243) | 34.35 (1855, 194) | 82.19 (4438, 210) | 0 | **0** | 0 |
| `gamma` | cont120 | 18.0 | 143.56 (2584, 288) | 32.5 (585, 140) | 89.94 (1619, 213) | 0 | **0** | 0 |
| `dense` | cont120 | 18.0 | 99.78 (1796, 224) | 19.22 (346, 70) | 8.94 (161, 17) | 3.67 (66, 17) | **3.56 (64, 17)** | 3.94 (71, 17) |
| `load` | cont120 | 11.6 | 33.04 (383, 108) | 9.49 (110, 31) | 21.65 (251, 55) | 2.85 (33, 7) | **2.76 (32, 7)** | 2.76 (32, 7) |
| `mix` | cont120 | 18.0 | 127.5 (2295, 187) | 16.78 (302, 39) | 90.0 (1620, 187) | 6.22 (112, 109) | **0** | 0 |
| `sparse` | cont600 | 12.0 | 69.17 (830, 107) | 14.0 (168, 28) | 69.17 (830, 107) | 0 | **0** | 0 |
| `loud` | cont120 | 54.0 | 136.76 (7385, 233) | 32.83 (1773, 130) | 80.0 (4320, 233) | 0.07 (4, 2) | **0.04 (2, 1)** | 0.11 (6, 1) |
| `mix3` | cont120 | 18.0 | 129.33 (2328, 236) | 28.28 (509, 84) | 80.33 (1446, 196) | 18.83 (339, 80) | **0** | 0 |
| `uniform` | cont120 | 18.0 | 160.39 (2887, 261) | 59.61 (1073, 139) | 95.67 (1722, 222) | 0 | **0** | 0 |

The revised rule passed: 6 events in 516 run-hours of the rows with an impact process other than `dense`, and no run with more than one event.

**The independent review then showed that the pass did not hold beyond the tested cases.** Round 2 had only hard groups of 30 % and 12 %. The reviewer ran a rarer group (two fixed sizes of 1 and 3 m/s², period 3.1 s with jitter, seeds 9100 to 9105 and 9200 to 9203) and found, per run:

| Hard impacts | Learning | Events per hour, `cluster_z4_run_v2` |
| --- | --- | ---: |
| 5 % | 2 min | 52 to 59 in 6 of 6 runs |
| 5 % | 10 min | 0 |
| 2 % | 10 min | 7 to 27 |
| 2 % | 1 h | 17 to 26 |
| 1 % | 1 h | 10 to 16 |

Every hard impact triggered for the whole run. The cause is the same as in round 1: the +2 sigma quantile sees a group only from about 2.3 % of the impacts on, a group that is missing in a short learning phase is not seen at all, and what lies above the end line was never learned. The statement of the earlier version of this note, that a hard group is covered down to about 2 % of the impacts, was wrong.

**Second revision (`cluster_z4_run`, the third version):**

1. The lines enclose the third-largest learned value `R` with a margin, so a level that occurred three times is covered whatever its share.
2. In continuous mode an impact value above the end line is kept as pending, and three pending values within the horizon are learned. A group that was not in the learned set costs three events and is then covered by 1. The review of round 3 showed that this holds only for a group that appears at its full size and recurs within the horizon, and that point 1 learns a growing level silently ([section 6.7](#67-review-of-the-third-version)).

It was developed on the reviewer's seeds. On the seeds of rounds 1 and 2 it gives 8 events in 996 run-hours of the rows with an impact process other than `dense`, against 9 for `cluster_z4_run_v2` (columns in the result files, not independent).

### 6.3 Third round

Round 3 (`validation.csv`, seeds 900 to 905) repeats all earlier cases and adds the reviewer's cases and the default learning time of 1 h ([section 2](#selection-and-confirmation)):

| Case | Mode | Hours | `stage_a` | `q999_k10` | `cluster_z4_run_v2` | **`cluster_z4_run`** | `cluster_z3_run` | `gap_z4_tol1_run` |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `steady` | cont120 | 36.0 | 0.86 (31, 3) | 0 | 0.86 (31, 3) | **0.86 (31, 3)** | 0.86 (31, 3) | 0.86 (31, 3) |
| `regular` | cont120 | 54.0 | 139.54 (7535, 315) | 40.39 (2181, 242) | 0 | **0** | 0.5 (27, 2) | 0 |
| `regular` | fixed120 | 54.0 | 64.02 (3457, 203) | 30.91 (1669, 152) | 0.02 (1, 1) | **0.02 (1, 1)** | 1.22 (66, 25) | 0.02 (1, 1) |
| `regular` | cont600 | 54.0 | 85.69 (4627, 121) | 14.63 (790, 59) | 0.02 (1, 1) | **0.02 (1, 1)** | 0.56 (30, 3) | 0.02 (1, 1) |
| `regular` | fixed600 | 54.0 | 40.41 (2182, 126) | 9.17 (495, 29) | 0 | **0** | 0.93 (50, 15) | 0 |
| `jitter` | cont120 | 54.0 | 142.0 (7668, 288) | 38.63 (2086, 79) | 0.04 (2, 1) | **0.04 (2, 1)** | 0.8 (43, 3) | 0.04 (2, 1) |
| `jitter` | fixed120 | 54.0 | 55.81 (3014, 184) | 27.65 (1493, 133) | 0 | **0** | 0.2 (11, 4) | 0 |
| `slip` | cont120 | 54.0 | 142.96 (7720, 215) | 36.96 (1996, 125) | 0.02 (1, 1) | **0.02 (1, 1)** | 0.52 (28, 3) | 0.02 (1, 1) |
| `gamma` | cont120 | 18.0 | 136.22 (2452, 201) | 45.39 (817, 96) | 0 | **0** | 0.28 (5, 2) | 0 |
| `dense` | cont120 | 18.0 | 102.83 (1851, 211) | 30.44 (548, 130) | 3.83 (69, 15) | **3.83 (69, 15)** | 4.89 (88, 15) | 3.83 (69, 15) |
| `load` | cont120 | 11.6 | 28.55 (331, 84) | 7.5 (87, 32) | 2.59 (30, 6) | **2.59 (30, 6)** | 2.67 (31, 6) | 2.59 (30, 6) |
| `mix` | cont120 | 18.0 | 133.28 (2399, 290) | 21.61 (389, 95) | 0 | **0** | 0 | 0 |
| `sparse` | cont600 | 12.0 | 66.83 (802, 95) | 10.08 (121, 29) | 0 | **0** | 0.08 (1, 1) | 0 |
| `loud` | cont120 | 54.0 | 139.0 (7506, 280) | 37.72 (2037, 132) | 0.02 (1, 1) | **0.02 (1, 1)** | 0.57 (31, 3) | 0.2 (11, 1) |
| `mix3` | cont120 | 18.0 | 132.61 (2387, 193) | 19.78 (356, 99) | 0 | **0** | 0 | 0 |
| `uniform` | cont120 | 18.0 | 135.11 (2432, 242) | 34.22 (616, 103) | 0 | **0** | 0 | 0 |
| `hard1` | cont120 | 6.0 | 63.33 (380, 90) | 12.67 (76, 15) | 12.83 (77, 15) | **3.0 (18, 3)** | 3.0 (18, 3) | 12.83 (77, 15) |
| `hard1` | cont600 | 6.0 | 54.33 (326, 62) | 12.33 (74, 19) | 12.33 (74, 17) | **3.0 (18, 3)** | 3.0 (18, 3) | 12.33 (74, 17) |
| `hard1` | cont3600 | 6.0 | 41.67 (250, 51) | 4.67 (28, 6) | 13.33 (80, 17) | **0** | 0 | 13.33 (80, 17) |
| `hard2` | cont120 | 6.0 | 102.0 (612, 134) | 17.0 (102, 28) | 19.17 (115, 27) | **2.5 (15, 3)** | 3.67 (22, 5) | 19.17 (115, 27) |
| `hard2` | cont600 | 6.0 | 54.5 (327, 75) | 6.5 (39, 15) | 18.67 (112, 27) | **1.5 (9, 3)** | 1.5 (9, 3) | 18.67 (112, 27) |
| `hard2` | cont3600 | 6.0 | 46.67 (280, 64) | 2.17 (13, 3) | 22.33 (134, 32) | **0** | 0 | 22.33 (134, 32) |
| `hard5` | cont120 | 6.0 | 99.83 (599, 129) | 20.83 (125, 58) | 38.0 (228, 60) | **1.5 (9, 3)** | 1.5 (9, 3) | 38.0 (228, 60) |
| `hard5` | cont600 | 6.0 | 74.67 (448, 96) | 2.5 (15, 10) | 8.67 (52, 52) | **0** | 0 | 8.67 (52, 52) |
| `hard5` | cont3600 | 6.0 | 59.5 (357, 74) | 1.0 (6, 3) | 0 | **0** | 0 | 0 |
| `hard2v` | cont600 | 6.0 | 85.5 (513, 110) | 20.33 (122, 29) | 9.5 (57, 14) | **2.17 (13, 3)** | 3.83 (23, 5) | 9.5 (57, 14) |
| `hard5far` | cont600 | 6.0 | 78.83 (473, 82) | 15.83 (95, 20) | 5.0 (30, 16) | **0.83 (5, 3)** | 1.17 (7, 3) | 5.0 (30, 16) |
| `hard2v` | cont3600 | 6.0 | 61.0 (366, 80) | 5.83 (35, 8) | 6.67 (40, 11) | **0.83 (5, 2)** | 0.83 (5, 2) | 6.67 (40, 11) |
| `hard5far` | cont3600 | 6.0 | 62.17 (373, 65) | 6.17 (37, 9) | 1.5 (9, 9) | **0** | 0 | 1.5 (9, 9) |
| `logt5` | cont120 | 6.0 | 118.83 (713, 147) | 15.83 (95, 26) | 2.33 (14, 3) | **2.0 (12, 3)** | 2.67 (16, 3) | 2.33 (14, 3) |
| `logt5` | cont3600 | 6.0 | 56.0 (336, 63) | 6.67 (40, 10) | 2.33 (14, 4) | **1.17 (7, 2)** | 1.17 (7, 2) | 2.33 (14, 4) |
| `logt3` | cont120 | 6.0 | 130.5 (783, 197) | 27.33 (164, 60) | 7.83 (47, 11) | **4.17 (25, 6)** | 5.0 (30, 7) | 7.83 (47, 11) |
| `logt3` | cont3600 | 6.0 | 66.33 (398, 76) | 11.33 (68, 21) | 4.67 (28, 8) | **3.0 (18, 5)** | 3.0 (18, 5) | 4.67 (28, 8) |
| `drift` | cont120 | 12.0 | 88.83 (1066, 118) | 17.92 (215, 38) | 0 | **0** | 0.25 (3, 2) | 0 |
| `regular` | cont3600 | 54.0 | 61.17 (3303, 89) | 6.87 (371, 25) | 0 | **0** | 0.44 (24, 3) | 0 |
| `jitter` | cont3600 | 54.0 | 62.44 (3372, 99) | 7.3 (394, 14) | 0.06 (3, 1) | **0.06 (3, 1)** | 0.56 (30, 4) | 0.06 (3, 1) |
| `sparse` | cont3600 | 12.0 | 53.83 (646, 66) | 7.58 (91, 15) | 0 | **0** | 0.08 (1, 1) | 0 |
| `loud` | cont3600 | 18.0 | 61.0 (1098, 78) | 6.28 (113, 14) | 0.06 (1, 1) | **0.06 (1, 1)** | 0.56 (10, 3) | 0.06 (1, 1) |
| `dense` | cont3600 | 6.0 | 8.83 (53, 12) | 0 | 8.83 (53, 12) | **8.83 (53, 12)** | 8.83 (53, 12) | 8.83 (53, 12) |
| `step` | cont120 | 11.0 | 99.33 (1090, 66) | 26.06 (286, 33) | 0.09 (1, 1) | **0.09 (1, 1)** | 1.55 (17, 3) | 0.09 (1, 1) |

- **Recurring impacts of varying strength** (`regular`, `jitter`, `slip`, `gamma`, `mix`, `mix3`, `uniform`, `sparse`, `loud`, `drift`; 18 rows): 10 events in 666 run-hours, 0.015 per hour. The 95 % bound of the pooled rate is 0.025 per hour. No run had more than one event. A single row cannot show the limit of 0.1 per hour: the worst row has 3 events in 54 h, which bounds its rate at 0.14 per hour, and a row of 54 h without an event bounds it at 0.06.
- **Three channels, not nine.** A synthetic row holds the maximum over the three axes, so three channels are judged. A node judges nine. If the axes behaved independently, its rate would be up to three times the numbers here.
- **Rare hard groups** (`hard…`, 13 rows, 78 runs): 92 events in all, at most 3 in a run. With 1 h of learning the group is in the learned set and gives no event when it has a fixed size, and 5 events in 6 runs when the impacts vary (`hard2v`). With shorter learning the first three hard impacts are events and the group is then learned. `cluster_z4_run_v2` gives 0 to 38 events per hour in the same runs: 0 only for a group of 5 % after 1 h of learning, 1.5 to 22 in the other rows with 1 h. **The limit of 3 per run holds only for a group that recurs within the horizon.** In the review a burst of hard impacts every 70 min gave up to 7 events per run without end, and a 1 % group that appeared after learning gave up to 4 ([section 6.7](#67-review-of-the-third-version)). What the learning costs in sensitivity is in [section 6.5](#65-weak-single-impacts).
- **Heavy tails** (`logt5`, `logt3`): 2.0 and 1.17 events per hour with 5 degrees of freedom (2 min and 1 h of learning), 4.17 and 3.0 with 3. The learning of recurring levels lowers this against `cluster_z4_run_v2` (7.83 and 4.67 with 3) but does not remove it, and it costs sensitivity (`min95` 20 to 30 m/s² with 3 degrees of freedom). Every law of the earlier rounds has a lighter tail than log-normal, so this is the first test against a heavier one.
- **Drift** of the impact strength by ±30 to ±50 % within 10 to 15 min: no event.
- **`dense`:** with 2 min of learning an impact every 2.4 s gave 0 events and every 2 s 0 in 6 h. Every 1.5 s the rule equals stage A: 69 events in 6 h with 2 min of learning and 53 with 1 h. `q999_k10` gave 0 and 0 events there and detects a single impact from 8 m/s². It is the setting for a machine with an impact in most windows. It is not the answer for an impact every 2 s or 2.4 s: 268 and 280 events in 6 h.
- **`load`, `step` and `steady`:** [section 6.6](#66-load-change-and-steady-vibration).

### 6.4 Recordings

`recordings.csv`: nine channels, the learning time each recording was made with, continuous mode. The probe adds an impact to the X axis only, in every third armed window without an event.

| Recording | Armed windows | `stage_a` | `q999_k10` | `tail2` | **`cluster_z4_run`** | `cluster_z3_run` | `min95` on X, stage A → rule (probes) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `v2a-quiet-70min`, 600 s learning | 3615 | 0 | 0 | 0 | **0** | 0 | 0.4 → 0.4 m/s² (1205) |
| `abnahme-a-fensterprobe-20261216-134700`, 30 s | 29 | 0 | 0 | 0 | **0** | 0 | 0.4 → 0.4 m/s² (9) |
| `abnahme-a-fensterprobe-20261216-134832`, 30 s | 29 | 0 | 0 | 0 | **0** | 0 | 0.4 → 0.4 m/s² (9) |
| `abnahme-a-klopfen-20261216-135050`, 120 s (**regression**) | 135 | 14 | 4 | 4 | **0** | 0 | 2 → 20 m/s² (30 and 45) |

`cluster_z4_run_v2`, the recommended rule, gives the same values as `cluster_z4_run` in all four rows: no event, and `min95` of 0.4, 0.4, 0.4 and 20 m/s².

- **The replay model holds on real data.** For stage A it gives the 14 events that the device started (2 from peak and 12 from kurtosis at window level). `q999_k10` gives 4 events, all from kurtosis, as the [design note's replay](baseline-v2-design.md#known-limit-recurring-impacts-of-varying-strength) does for 99.9 % and `k` 10. `tail2` gives 4 events, 3 from RMS and 1 from kurtosis, as the replay on the stage A threshold branch (commit `0e28c78`) reported.
- **The 70 min quiet recording confirms** that the rule does nothing without a cluster: no event and the same sensitivity. The two window-check recordings have 29 armed windows each and confirm almost nothing. None of the three says anything about the impact lines.
- **The knock recording shows the fix, not more.** It is the recording that revealed the problem, its strength range set the generator's spreads, and it has 135 armed windows with about 45 knocks. Zero events there bound the rate at 80 per hour, not at 0.1. It also shows the price: with about 40 learned knocks (2 min, one every 3 s) the margin is `z_n` = 5.7 standard deviations, and a single impact on X needs 20 m/s² (8 m/s² with `z` = 3, 2 m/s² with stage A).

### 6.5 Weak single impacts

**The target "weak single impacts stay detected" is met in the quiet state only.** In the learned impact state the rule trades sensitivity for silence. The table gives `min95` in m/s² from round 3 (`validation_detail.csv`) for periods of 3 / 5 / 8 s, or 3.1 / 5.3 / 8.4 s with jitter. Learned impacts have a mean peak of 1 m/s².

| State | Stage A | Recommended rule (both versions) |
| --- | ---: | ---: |
| Quiet, bench level (synthetic level 1) | 0.4 | 0.4 |
| Quiet recording of 70 min, X axis | 0.4 | 0.4 |
| Steady vibration, level 10 (0.5 m/s² RMS) | 5 | 5 |
| Steady vibration, level 100 (5 m/s² RMS) | 50 | 50 |
| **Continuous, 1 h learning (default), spread 33 %** | 2 / 2 / 2 | **5 / 5 / 5** |
| **Same, spread 50 %** | 3 / 2 / 2 | **8 / 8 / 8** |
| **Same, spread 65 %** | 3 / 3 / 3 | **12 / 12 / 20** |
| Continuous, 1 h learning, with jitter, spread 33 / 50 / 65 % at 3.1 s | 2 / 3 / 3 | 5 / 8 / 12 |
| Same at 8.4 s | 1.5 / 2 / 2 | 5 / 12 / 20 |
| Continuous, 10 min learning, spread 33 % | 2 / 2 / 1.5 | 5 / 5 / 8 |
| Same, spread 50 % | 3 / 2 / 2 | 12 / 12 / 12 |
| Same, spread 65 % | 3 / 3 / 2 | 20 / 20 / 20 |
| Continuous, 2 min learning, spread 33 % | 2 / 1.5 / 1.5 | 5 / 8 / 8 |
| Same, spread 50 % | 2 / 2 / 2 | 12 / 20 / 20 |
| Same, spread 65 % | 3 / 2 / 1.5 | 20 / 30 / 30 |
| Same, last 30 min of the hour only, spread 33 / 50 / 65 % at 3 s | 1.5 / 2 / 2 | 5 / 8 / 20 |
| Fixed mode, 10 min learning, spread 33 % | 2 / 2 / 2 | 5 / 8 / 8 |
| Same, spread 50 % | 3 / 2 / 2 | 12 / 20 / 12 |
| Same, spread 65 % | 3 / 3 / 3 | 12 / 30 / 30 |
| Fixed mode, 2 min learning, spread 33 % | 2 / 2 / 1.5 | 8 / 30 / 50 |
| Same, spread 50 % | 3 / 3 / 2 | 20 / 50 / 50 |
| Same, spread 65 % | 5 / 3 / 3 | >50 / >50 / >50 |
| Fixed mode, 2 min learning, with jitter, spread 33 % | 3 / 2 / 2 | 20 / 20 / >50 |
| Same, spread 50 % and 65 % | 3 / 3 / 3 | 30 / >50 / >50 |
| Rare impacts, one every 20 s, spread 50 %: 10 min / 1 h learning | 1.5 / 1.5 | 30 / 12 |
| Rare impacts, one every 60 s, spread 50 %: 10 min / 1 h learning | 0.8 / 0.8 | >50 / 20 |
| Loud process (level 10, impacts of 20 m/s² mean) | 30 to >50 | >50 |
| Knock recording, X axis | 2 | 20 |

- **Quiet state:** unchanged. The kurtosis floor of 6 detects 0.4 m/s² at the bench noise level, the peak floor 0.5 m/s².
- **Learned impact state, continuous mode, default learning:** the rule needs 5 times the mean learned impact at a spread of 33 %, 8 to 12 times at 50 % and 12 to 20 times at 65 %. Stage A needs 1.5 to 3 times, but that sensitivity is the same property that gives its 61 to 62 false events per hour: the line lies inside the learned impacts.
- **Worst cases:**
  - **Rare impacts.** With one impact per minute the cluster has 10 members after 10 min and about 60 after 1 h. The margin `z_n` is wide, and the rule needs more than 50 m/s² and 20 m/s², where stage A needs 0.8 m/s². Stage A gives 53.83 events per hour in the two sparse scenarios with 1 h of learning.
  - **Fixed mode with 2 min of learning.** The line is frozen from 15 to 40 impacts. At spreads of 50 and 65 % the rule mostly needs 50 m/s² or more.
  - **Loud process.** The probe grid ends at 50 m/s², 2.5 times the mean learned impact, so the value says only that the rule needs more than that.
- **After a hard group was learned** (third version) the lines enclose the group, and a single impact must exceed it. `min95` in round 3: 5 m/s² with a 1 % group (`hard1`), 12 m/s² with 2 % (`hard2`), 12 to 20 m/s² with 5 % (`hard5`), 12 and 20 m/s² when the impacts vary (`hard2v`, 10 min and 1 h of learning), and more than 50 m/s² when the group is ten times as hard (`hard5far`, 10 min and 1 h). In the review a 1 % group at ten times the normal impact raised it to 20 to 30 m/s², against 5 m/s² with the recommended rule and its events ([section 6.7](#67-review-of-the-third-version)). The recommended rule is also far from the target in these cases: 1.5 to 12 m/s² with the events of the group, and more than 50 m/s² for `hard5far`.
- **Drifting strength** (`drift`, both versions): 30 m/s² over the hour and 12 m/s² in its last 30 min.
- **This cannot be avoided by an amplitude line.** A window with a single impact of the size of the learned ones looks like a learned window. Only time tells them apart, which is what the [gap gate](#optional-gap-gate) uses.
- **Learning time matters more than before.** Use the default of 1 h, or at least 10 min and about 100 impacts, when impacts are part of normal operation.
- **Not explored:** a `z` that follows the impact rate, so that a rare process gets a smaller margin per impact for the same rate per hour.

### 6.6 Load change and steady vibration

**Load change.** Rises that were found, of all rises:

| | Selection | Round 1 | Round 2 | Round 3 |
| --- | ---: | ---: | ---: | ---: |
| `load` (×2), recommended rule | 16/16 | 24/24 | 24/24 | 24/24 |
| `load`, `cluster_z4` without the sustained-rise test | 12/16 | | | |
| `step` (×1.3, ×1.5, ×2 at 8.4 s, two rises of ×2), recommended rule | | | | 30/30 |
| `step`, stage A | | | | 28/30 |

- **Most `load` runs do not test the new part.** Only the runs at level 2 with impacts need the sustained-rise test (6/6 in round 3, 4 of 4 in the selection). In the other three scenarios the cluster is absent or weak and stage A finds the step.
- **`step` tests it in every run:** 30/30 rises found, with 1 event in the 11 h before the first rise. Stage A misses a few rises, probably because an event is already running when the level rises.
- **A lasting rise gives one event after another.** After the step the sustained-rise event ends at `max` (30 s) and the next one starts at once: 372 events in the 6 runs of 31 min after the step, against 378 with stage A. That lasts until an adoption (stage B) or `baseline reset`, as with stage A.
- **The fast path does not see a sustained rise.** It is found at window level, when the run is 2 windows longer than the longest learned one.

**Steady vibration and the events before the step.** These are stage A's own, and the rule leaves them unchanged. Two sources show in the detail files:

- **Steady vibration above the floors.** Stage A triggers on the peak channel now and then, because the largest sample of Gaussian noise has a long upper tail that `Q99 + 3 × spread` does not cover completely.

  | Level | RMS | Stage A and rule, selection (8 h) | Round 3 (12 h) | `q999_k10`, round 3 |
  | --- | ---: | ---: | ---: | ---: |
  | 1 | 0.05 m/s² | 0 | 0 | 0 |
  | 10 | 0.5 m/s² | 2.0 per hour | 1.08 per hour | 0 |
  | 100 | 5 m/s² | 0.62 per hour | 1.5 per hour | 0 |

  At bench level the floors hide this, which is why the 70 min quiet recording has no event. This is a property of stage A and outside this work package. It rests on the Gaussian assumption; recording D1 of the protocol checks it. If it holds, `trigger quantile 99.9` is the remedy for such machines.
- **Impacts that rise above the background only now and then** (level 10 with impacts of 1 m/s² mean, below the noise peak of 2 m/s²): 6.9 events per hour for stage A and 6.9 for the rule. Too few windows stand out to form a cluster, so they stay rare events.

### 6.7 Review of the third version

The second review reproduced round 3 and then ran cases that round 3 did not hold. **The third version failed it.** The numbers below are the reviewer's, not part of the result files: seeds 12000 to 12003 and 12100 to 12103, 1 h of learning, continuous mode, impacts of 1 m/s² mean peak every 3.1 s with a spread of 33 %, 2 h armed (3 h for the bursts), four runs per case. Events are counted per run. `min95` is given for the first and the last 30 min of the armed time.

| Case | `cluster_z4_run_v2` (recommended) | `cluster_z4_run` (third version) |
| --- | --- | --- |
| Healthy process, spreads of 33, 50 and 65 % (12 runs, 24 h) | 2 events | 2 events, and 17 learnings of a recurring level, about 0.7 per hour, with peak values of 2.7 to 9.6 m/s² |
| Fault impact once per minute, growing by 2 % per minute to ten times the normal impact | 35 to 53 events, the first at a fault strength of 3.4 to 5.4 m/s²; `min95` 5 → 5 to 8 m/s² | **0 events in 4 of 4 runs**, 0 to 2 learnings; `min95` 5 → 50 m/s² |
| Fault impact every 5 min, growing by 2 % per minute to 3.3 times | 0 to 3 events | 0 events in 4 of 4 runs, 2 to 4 learnings |
| Fault impact every 5 min, growing by 5 % per minute to ten times | 18 to 20 events, one at every fault impact from 3.4 to 4.3 m/s² on | 5 to 8 events, then silent; `min95` 5 → 20 m/s² |
| Same, growing by 10 % per minute | 21 to 22 events, without end | 5 to 6 events, then silent; `min95` 5 to 8 → 20 m/s² |
| Whole impact process growing by 2 % per minute for 1 h | 0 to 1 event; `min95` 5 to 8 → 12 to 20 m/s² | 0 to 1 event; `min95` 5 to 8 → 12 to 20 m/s² |
| Burst of 5 hard impacts (×3) within 1 min, every 51 min | 3 to 9 events | 2 to 4 events |
| Same burst every 70 min, longer than the horizon | 2 to 7 events | 2 to 7 events, about 2 per burst, without end |
| 1 % of the impacts three times as hard, from arming on | 4 to 9 events | 2 to 4 events, then silent |
| Same with a spread of 50 % | 0 to 3 events | 0 to 2 events |
| 1 % of the impacts ten times as hard, from arming on | 24 to 30 events, without end | 3 to 6 events in the first 20 min, then silent; `min95` 20 to 30 m/s² from the first half hour on, against 5 |

What this shows:

- **The anchor is a silent ratchet.** [`fit_channel`](../../tools/research/impact_threshold/rules.py) puts the trigger 25 % and the end line 12.5 % of the log distance between cluster median and `R` above `R` (lines 147 to 153). The replay learns every value inside the end line as an ordinary window (line 303). An impact a little harder than `R` therefore enters the learned set without an event and without a pending value. After three of them `R` has moved up, and both lines with it. Nothing limits how far. In the row of the fault that grows once per minute two of the four runs had no learning of a recurring level at all: the pure ratchet learned a fault of ten times the normal impact.
- **"Three events, then reported" was wrong** for any level that is reached in steps smaller than the anchor margin. It holds for a level that appears at its full size, and then the three events are all the device ever says about it.
- **The proposed mitigation does not work.**
  - *The reference.* The design's reference stores `center`, `spread`, `lo` and `hi` per channel, and the health ratio compares centers. Impacts in a third of the windows or fewer do not move the center: the learned peak center stayed at 0.223 to 0.225 m/s² in every run, also with the fault at ten times the normal impact. "The reference never learns it" therefore protects nothing. A reference that protects would need an impact-level health value, for example the cluster median or `R` against their values when the reference was captured.
  - *The notice.* It exists as a proposal only. The replay does not count or output a learning, the firmware has no such notice, and the design's adopted notice carries the old and new center, which do not change here. A notice for this rule would have to be new: channel, time, old and new `R` or trigger, and the reason (three pending values, or a rise of `R` by ordinary learning). On the healthy process of the first row it would fire about 0.7 times per hour (17 in 24 run-hours on three channels), so it could not single out a fault. And the ratchet path has no moment at which to send it, unless every rise of `R` is reported.
  - *The design.* Learning three isolated events contradicts rule 5 of the design's [learning rules](baseline-v2-design.md#5-learning-rules). The third version is a change of the design, which its owner has to decide, and not an application of its adoption rule.
- **The rule of the second round fails where it is known to fail, and visibly.** It keeps giving events for a group it has not learned, including a growing fault. That is the reason for the recommendation.
- **A slow rise of the whole process** is followed by both versions without an event. That is the continuous mode of the design, which learns what stays inside the end line; the design assigns such trends to the reference and the health ratio (stage C). Here the center does not move either, so the same impact-level health value is missing for both versions.
- **Healthy runs:** the 2 events in 24 h come from one draw. The runs with spreads of 50 and 65 % on seed 12001 share their random numbers, and the same impact triggers in both.

**Open work, not implemented and not tested:**

1. Freeze `R` at arming, so that only the levels of the learning time are enclosed and nothing ratchets. A new group then triggers without end, as with the second-round rule, unless it is adopted by an explicit, reported step.
2. Or cap the growth of `R` per horizon against the reference, for example to a set share above the `R` of the reference.
3. Or report every rise of `R` by more than a set share, with the healthy rate of that notice measured first.
4. In each case add the impact-level health value above, and test with growing faults, bursts and groups that appear after learning among the confirmation cases.

## 7. Limits and assumptions

**Limits of the rule**

- **Sensitivity in the learned impact state** drops as [section 6.5](#65-weak-single-impacts) shows. This is the main cost and needs a [decision](#decision-needed).
- **A strength group that the learned set does not hold triggers at every impact**, without end: 0 to 38 events per hour for a group of 1 to 5 % of the impacts in round 3. The spread estimate sees a group only from about 2.3 % of the impacts on, and what lies above the end line is never learned. This is the failure found by the first review. It is accepted here because it is visible.
- **The third version is a silent ratchet** and is not recommended as it stands. It learns a level that recurs three times, and it learns a level that grows in small steps without any event. A fault that grew to ten times the normal impact gave no event, and no notice exists ([section 6.7](#67-review-of-the-third-version)).
- **Heavy tails.** With a log-Student-t strength the rule gives 2.3 to 7.8 events per hour, the third version 1.2 to 4.2 ([section 6.3](#63-third-round)). Nothing is known about the tails of real machines.
- **Dense impacts.** When most windows contain an impact (every 1.5 s), there is no quiet body to separate the cluster from, and the rule equals stage A. `quantile 99.9` with `k` 10 gave no event there.
- **Impacts near the background** that only sometimes stand out stay events, as in stage A.
- **Third version: the limit of three events per run holds only for a level that recurs within the horizon.** A burst of hard impacts every 70 min gave 2 to 7 events per run without end, and a 1 % group that appeared after learning up to 4.
- **Fixed mode** never learns a new level and needs long learning: with 2 min the rule is silent but needs 8 to more than 50 m/s² for a single impact.
- **Third version: three outliers during learning** raise the lines for one horizon, because the lines enclose the third-largest learned value. One or two do not.

**Assumptions**

- **Impact strengths are log-normal** in the upper half of the cluster. Gamma, uniform, two-group and three-group strengths have lighter tails and were silent. The heavier log-Student-t was not.
- **Background:** stationary Gaussian noise per window, with an optional slow swing. Real machines are not like that.
- **Pulse model:** an impact adds energy and a peak to one window, with a duty of 0.002, and is never split between two windows. The fixed duty makes RMS and kurtosis of an impact window follow from its peak and limits kurtosis to 500. Real impacts differ in length, and a real ring-down that crosses a window edge gives two impact windows in a row; the sustained-rise test learns such runs, but this is not simulated.
- **Window level only.** The fast path, the drop side and stage B are not modelled. The fast path reads the same peak trigger, so it should follow, but only a firmware replay with raw data can show it.
- **Synthetic rows hold the maximum over three axes**, so three channels are replayed and a node with nine channels can have up to three times the rates. Nine channels are replayed only on the recordings.
- **Probe:** one added impact per window on one axis, judged at window level. Detection by the fast path within 100 ms is not part of the numbers.
- **Horizon:** all runs use the default horizon of 1 h and at most 2 h of data. Longer horizons are covered only by the histogram check in [section 8](#8-memory-and-compute-on-the-node). The forgetting of the longest run is not simulated.
- **The margin factor `z_n`** was set by a Monte Carlo test on normal samples ([`test_rules.py`](../../tools/research/impact_threshold/test_rules.py)), not derived. With the final spread estimate the mean exceedance is 0.3 to 0.7 times the nominal one from 24 impacts on.
- **Real impact data:** one recording, 4 min, hand knocks, one sensor position.
- **No version has passed an independent review.** The first failed its confirmation, the second and the third passed theirs and failed the review that followed. The recommended rule is the second one with the failure that its review found. Nothing was run to confirm that choice.

## 8. Memory and compute on the node

The rule needs **no additional learned data**. It reads the learned set that stage A already keeps.

| Item | Cost |
| --- | --- |
| Band task, per channel and recomputation | Today 4 rank selections (center, lo, hi, MAD). New: 1 rank count (values above the split) and 4 selections (A, B, C, body hi), so 9 queries instead of 4. Plus 3 `logf`, 2 `expf` and, for RMS, 2 `sqrtf`. The third version adds one selection (`R`) and one `logf` |
| Band task, total | About 2.3 times the selection work of today (2.5 times with the third version). With the estimate of the [compact learned set](../research/compact-learned-set.md#recommendation) (30 ms per recomputation for 9 channels up to a 1 h horizon, 100 ms at 24 h, every 10 windows) that is about 70 ms or 0.7 % of core 0, and about 225 ms or 2.3 % at 24 h. The 24 h value is more than twice the roughly 1 % of core 0 that the compact learned set reaches there today, so a horizon of 24 h needs either a measurement that shows less or a recomputation every 20 to 30 windows. **Estimate, not measured** |
| Capture task, per window and channel | 2 comparisons and 1 increment for the run counter (one more comparison for the pending test of the third version). The trigger comparison is unchanged, also on the fast path, because both read the cached trigger |
| RAM for the lines | Body trigger, body end and split (3 × `float`) and the cluster size (`uint16_t`): 14 bytes per channel, 126 bytes for 9 channels per band copy. With the job result, the active band and the saved band about 0.4 KiB |
| RAM for the run test | Run counter (`uint8_t`) and the longest run per hour block of the horizon (up to 24 × `uint8_t`): 25 bytes per channel, 225 bytes. Both counters saturate at 255. A channel whose longest learned run is 253 windows or more has no sustained-rise test |
| RAM for pending values (third version only) | 3 × (`float` value, `uint32_t` window number) per channel: 24 bytes, 216 bytes. A `uint16_t` age in windows would overflow after 18.2 h, and the horizon may be 24 h. A pending value expires when it is older than the horizon. The design's pending buffer cannot hold these values: its windows expire after the `adopt window` of 10 min, so this needs its own buffer |
| Total new state | About 0.6 KiB (0.8 KiB with the third version) |
| Learned set | Unchanged: about 485 KiB including scratch |
| Gap gate (optional) | 64 × `uint16_t` counts, a 64-bit history and a 64-bit mask: 144 bytes per node, and two bit operations per window |
| Data port | The channel STATUS has 12 reserved bytes. The new fields fit, so the rate does not change |

The stated band task numbers assume the queries cost what today's selections cost.

**Histograms.** All inputs are quantiles and one rank of the learned set. `monitor_learned_set.cpp` already answers both from the exact hour and the hourly histograms (`quantile_of`, `count_before`), so horizons beyond 1 h need no new structure. Up to a 1 h horizon the lines are exact. Beyond it the bin width enters `A`, `B`, `C` and, in the third version, `R`. A bin is at most 0.39 % wide, but a block with more than 320 occupied bins is coarsened by factors of two: to about 1.6 % for the peak channel and up to 3.1 % for kurtosis in these runs. `study.py --histogram` compares the lines of the third version from the hybrid set ([`learned_set.py`](../../scripts/learned_set.py)) with those from the exact values over a 4 h horizon:

| Scenario (period, spread, level) | RMS trigger | Peak trigger | Kurtosis trigger | Largest change of another line or the split |
| --- | ---: | ---: | ---: | ---: |
| 3 s, 33 %, 1 | −0.31 % | −0.12 % | +0.21 % | 0.68 % |
| 3 s, 65 %, 1 | −0.07 % | −0.43 % | −0.10 % | 1.59 % |
| 8 s, 50 %, 1 | +0.10 % | −0.08 % | +1.02 % | 0.74 % |
| 3 s, 50 %, 4 | −0.16 % | +0.06 % | −0.06 % | 0.14 % |
| 5.3 s with jitter, 50 %, 2 | −0.55 % | +0.52 % | +0.75 % | 0.55 % |

The largest change of a trigger is 1.0 %, of another line or the split 1.6 % (`histogram.csv`). This includes the coarser bins. It rests on one seed per scenario, a stationary process, and values that all enter the set: the replay's filter at the end line is not part of this check. A real recording of several hours with impacts must repeat it.

The longest run, the pending values of the third version and the gap table are not part of the learned set. They are counted online. The longest run is kept per hour block so that it forgets with the horizon (**not simulated**: the replay keeps the longest run for the whole run, and no run of the study is longer than two hours). The gap counts are halved when their sum reaches 2,048.

## 9. Shell, settings and data port

| Area | Change |
| --- | --- |
| Shell | `trigger impact <z>\|off`: margin of the impact lines, 2 to 8, default 4. `off` gives stage A. It restarts learning like `trigger learn`, because the learned set was admitted under other end lines |
| Shell output | `events` and `baseline` print per channel the cluster size, the impact trigger, the body trigger and body end and the longest run, and whether an event started as a sustained rise |
| Notice | None in the recommended rule: it learns nothing that stage A would not learn. A learning of impact levels (third version or a guarded form) needs a new notice that does not exist in the design or the firmware: channel, time, old and new `R` or trigger and the reason. The design's adopted notice carries the old and new center, which do not change. Its rate on a healthy process must be measured first; the third version would send about 0.7 per hour ([section 6.7](#67-review-of-the-third-version)) |
| Settings | A `float` `monitor.impact_z` (0 = off) in the saved settings and in the setup read, validate and save path. The settings version goes up by one |
| Saved band | The saved band holds `center`, `spread`, `lo` and `hi` today. Add the impact trigger, impact end, body trigger, body end, split and longest run per channel and raise its version. A node with an older saved band and the rule on starts a new learning |
| Data port line | `IMPACT <z>` and `IMPACT OFF`, same as on the shell, answered with the settings notice |
| Band header STATUS | State bit 7: impact rule on. Layout version stays 1 |
| Channel STATUS | Offsets 48 to 59, reserved today: body trigger (`f32`, 48), body end (`f32`, 52), cluster size (`u16`, 56, 0 without a cluster), run (`u8`, 58), longest run (`u8`, 59). The split is not sent: it is `center + 6 × spread`, and both are in the frame. Trigger and end at offsets 4 and 8 keep reporting the lines that judged the window; during a sustained-rise event the end line of its channel is the body end. |
| EVENT | Flag bit 7 (128): started by a sustained rise. The threshold field then carries the body trigger |
| `capture_xyz.py verify` | Decode the new fields. Ordering check: `body end ≤ body trigger ≤ trigger` and `center + 6 × spread ≤ end` for an active cluster |
| `events.py check` | Model the rule as the reference: cluster statistics from the same learned set, and the sustained-rise counter with its event end rule. Old recordings (state bit 7 clear) keep the stage A model |
| Live view | Draw the body trigger as a second line when a cluster is active, and mark sustained-rise events |
| Presets | The rule is independent of the presets. Decide per preset after field data whether it is on |
| Rhythm mode | Unchanged. With `trigger rhythm` on, peak and kurtosis are handled by the rhythm mode as today, and the impact lines apply to RMS only |

The meaning of `k` and `quantile` does not change. `quantile` now also sets how frequent impact windows must be to count as a cluster.

## 10. Firmware work package

**Goal:** the impact cluster lines and the sustained-rise test (`cluster_z4_run_v2`) in the firmware and in `events.py`, off by default until the bench acceptance, then on with `z` = 4. The anchor `R` and the learning of recurring impact levels are **not** part of the package.

| Step | Content | Estimate |
| --- | --- | --- |
| 1 | `monitor_learned_set`: extend `Stats` by the rank count above the split, the quantiles A, B, C and body hi, on the exact and the hybrid path. Host unit tests against `rules.fit_channel` | 1 day |
| 2 | `monitor.cpp`: lines per channel, saturating run counter with the longest run per hour block, sustained-rise start and end, EVENT flag, band hold, fixed mode. Fast path keeps reading the cached peak trigger | 2 days |
| 3 | Settings, shell, data port line, saved band and its version, setup protocol field | 1 day |
| 4 | Frames: header bit, channel fields, `frame_builder`, `capture_xyz.py`, protocol documentation, live view lines | 1.5 days |
| 5 | `events.py`: reference model, replay of old and new recordings, tests and a recorded fixture | 1.5 days |
| 6 | Bench acceptance by the protocol below, band task time and late-band count on the ESP32-S3, documentation and changelog | 1 day |
| | **Total** | **8 days** |
| Optional | Gap gate: table, expected flag at the window start so that the fast path can use it, frames and reference model | 2 days |

Dependencies: none on stage B for this package. The estimate is 0.5 days below that of the earlier version of this note, which included the pending impact values. A learning of impact levels would depend on stage B parts that the firmware does not have: a pending buffer, the pending verdict (`verdict_pending` is marked as stage B in [`monitor.hpp`](../../main/monitor.hpp)) and a notice. None of that is in the 8 days, and it should not be built before the follow-up study of [section 6.7](#67-review-of-the-third-version).

**Acceptance:** `events.py check` accepts every new recording. The knock check of the design (knock every 3 s, 2 min of learning, 2 min armed) gives no event. The checks A to D of the protocol below meet their expectations. **A4 and A7 are not pass or fail for this package.** They measure the documented limit and the detection of a growing fault, and they are the gate for any later learning of impact levels: at most three events per channel for a new group, and a growing fault must not stay silent.

## 11. Measurement protocol for new recordings

All recordings: full profile with raw data, band groups and events (`capture_xyz.py record`), sensor mounted as in the knock check, range noted. Write down the knock tool, the place and the times of every deliberate single impact. Recordings stay under `docs/lokal/aufnahmen/` and out of Git. Long runs go to evenings or weekends as usual. Replay each recording with `study.py` (add it to `RECORDINGS`) before and after the firmware change, and with `events.py check` after it.

How long a run must be: a run with no event bounds the rate at 3 / duration with 95 % confidence. 10 min bound it at 18 events per hour, 1 h at 3 per hour. The two-minute knock check cannot show a rate below 90 per hour.

| # | Recording | Settings | Expectation |
| --- | --- | --- | --- |
| A1 | Knock by hand every 3 s, **soft**, 2 min learning, 10 min armed | `trigger learn 2m`, continuous | No event. Cluster size and lines plausible in the band group |
| A2 | As A1, **hard** knocks | | No event |
| A3 | As A1, strength **varied on purpose** between soft and hard | | No event. This is the case of the failed check |
| A4 | **New strength group.** Knock every 3 s with one tool for the learning time and 5 min more, then add a clearly harder knock with a steel tool about every 20th knock for 20 min. Repeat with 2 min and with 10 min of learning | `trigger learn 2m`, `trigger learn 10m` | With the recommended rule an event at most hard knocks, without end: count them. This is the documented limit and the case that failed twice in the study ([section 6.2](#62-second-round-review-and-second-revision)). Gate for a later learning of impact levels: at most 3 events per channel, each reported |
| A5 | Knock every 8 to 10 s, varied, 5 min learning, 20 min armed | `trigger learn 5m` | No event. Small cluster at arming |
| A6 | Mechanical knocker (solenoid or cam) for 1 to 2 h | default learning | At most 1 event. Gives the first real strength distribution over more than 1,000 impacts |
| A7 | **Growing fault.** As A1 with 10 min of learning, then add one knock per minute with a second tool that starts as hard as the others and grows a little every minute to clearly harder over 30 min | `trigger learn 10m` | Events from the growing knock once it is clearly above the learned ones, and they continue. Note at which strength the first one comes. Gate for a later learning of impact levels: this must not stay silent ([section 6.7](#67-review-of-the-third-version)) |
| B1 | Quiet sensor, reference impacts of graded size: steel ball dropped on the mounting plate from 1, 2, 5, 10 and 20 cm, 10 times each | learned quiet | Detection per height. Gives the quiet sensitivity in physical terms and maps it to the 0.4 m/s² of the replay |
| B2 | As A3, and from minute 5 the same reference impacts between the knocks and together with them | | Detection per height in the learned impact state. Compare with [section 6.5](#65-weak-single-impacts) |
| C1 | Hammer on metal near the sensor: 20 blows at three strengths, 30 s apart | learned quiet | Every blow is an event. Check clipping at the chosen range and how many windows the ring-down fills |
| C2 | Hammer blow every 5 s for 2 min of learning and 10 min armed | | No event. Checks the cluster with a ring-down that crosses window edges |
| D1 | Steady vibration above the floors (fan or motor with unbalance, RMS above 0.2 m/s²), 1 h at each of two levels | default | Count the events. The Gaussian model expects about 1 to 2 per hour and level from the peak channel with stage A alone ([section 6.6](#66-load-change-and-steady-vibration)) |
| D2 | As D1 with knocks every 3 s on top | | No event from the knocks |
| D3 | As D2, then raise the level by about 50 % and by 100 % | | A sustained-rise event within 6 s of each step, then one event after another while the level stays |
| D4 | As D1, stop the vibration for 5 s | | One drop event that ends (open stage A check) |
| E1 | Knocks faster than every 2 s for 5 min | | Maps the [dense limit](#7-limits-and-assumptions). Events are expected |
| F1 | A1, then `store`, restart, 5 min armed | | The restored band has the same lines. No event |

## 12. What the historical data must show

The synthetic impacts follow assumed laws. The [historical acceleration data](../../TODO.md) of about ten years can replace the assumptions if they contain raw data or window statistics at a known rate:

- **Strength distribution of recurring impacts** on real machines: is the upper tail log-normal, lighter or heavier? The margin `z` = 4 stands for 1 impact in 30,000 above the line only if the log-normal tail holds. With a log-Student-t tail the study gives 2.3 to 7.8 events per hour.
- **Several strength groups**, how rare the hardest group is and how often a new group appears. The recommended rule gives an event at every impact of a group that was not learned or that is rarer than about 2 % of the impacts, so this decides how much the open question 3 of [Decision needed](#decision-needed) matters in practice.
- **Stability over hours and days:** does the strength drift with load, temperature or wear? This decides the horizon and whether the sustained-rise test fires on normal operation.
- **Impact rates:** how many impact windows per minute occur, and how often more than every second window has one (the dense limit).
- **Quiet-body statistics above the floors:** how often does a peak exceed `Q99 + 3 × spread` on a healthy machine? This checks the 1 to 2 events per hour that the Gaussian model gives for stage A itself.
- **Labelled damage:** how strong were impacts from documented faults compared with the normal process impacts? This sets whether `z` = 4 leaves enough sensitivity or whether a lower `z` with more events is the better trade.

Needed per data set: sample rate and bandwidth, sensor and mounting, range and clipping, speed and load if available, and dates of damage or bearing changes. Data sampled below 10 kHz can be used for the distribution questions after converting to 1 s window statistics; the absolute thresholds do not transfer.

## 13. Reproduce

From the repository root, with the project environment (NumPy; SciPy is not needed):

```powershell
$py = "<main checkout>\.venv\Scripts\python.exe"
& $py -B -m unittest discover -s tools/research/impact_threshold     # 42 tests
& $py -B tools/research/impact_threshold/study.py --confirm <recordings>             # validation.csv, recordings.csv
& $py -B tools/research/impact_threshold/study.py --histogram        # histogram.csv
& $py -B tools/research/impact_threshold/study.py                    # selection.csv
& $py -B tools/research/impact_threshold/study.py --confirm <recordings> --round 1   # validation_round1.csv
& $py -B tools/research/impact_threshold/study.py --confirm <recordings> --round 2   # validation_round2.csv
```

`<recordings>` is the local folder with the `.xyz` files. Each run also writes a `_detail` file per scenario. The runs use all cores (`--workers` limits them). On a 16-thread PC that was busy with other work the third round took 21 min, and the selection and the rounds 1 and 2 about 6 min each.

The CSV files in [`tools/research/impact_threshold/`](../../tools/research/impact_threshold/) are the committed results; every number in this note comes from them, except the reviewer's tables in sections 6.2 and 6.7. The recommended rule is the column `cluster_z4_run_v2` in every file; `FROZEN` in `study.py` still names the third version, because the code was not changed after the runs. `runs.csv` lists when each file was written and the hashes of the code. Columns: `events` and `per_hour` over the armed `windows`, `ev_rms`, `ev_peak`, `ev_kurt` and `ev_run` by the channel that started the event (`ev_run` = sustained rise), `worst_run` = most events in one run, `step_found` = level rises found of all rises, `events_after_step` = events from the first rise to the end of the run, `min95` as defined above and `min95_late` for the last 30 min, `found_at_0.5` and `found_at_2` = share of the probes detected at 0.5 and 2 m/s², `expected_share` = share of the probes judged against the impact lines. The selection file holds all 16 rules of `rules.RULES`.
