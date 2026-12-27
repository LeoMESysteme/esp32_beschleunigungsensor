# Improving vibration fault detection

[Project overview](../../README.md) · [Improving fault detection, in plain words](../firmware/fehlererkennung-verbessern.md) · [Event detection](../firmware/ereigniserkennung.md) · [Baseline v2 design](../firmware/baseline-v2-design.md) · [Deployment profiles](../firmware/einsatzprofile.md) · [Bearing diagnosis](../bearing-diagnosis.md) · [Glossary](../glossar-fehlersuche.md#glossary)

**Status: research report of 2026-12-11, checked against the firmware and the scripts on 2026-12-22. None of the detectors it recommends is in the firmware yet.**

This report asks which faults the present detector (baseline v2, stage A) misses and which methods would find them. It compares detectors on bench recordings, on public recordings of bearings and rail tracks, and on faults added to a quiet recording. It estimates what each method costs on the ESP32-S3 and lists what a rail installation needs. New to signal processing? Read the [plain-language summary](../firmware/fehlererkennung-verbessern.md) first.

## Key numbers

| Question | Result | Evidence |
| --- | --- | --- |
| [Does one frequency band show a bearing fault that RMS, peak and kurtosis miss?](#induced-faults-on-real-bearing-rigs) | Yes: 56 of 56 fault windows against 6 of 56 (CITEF rig) | Measured replay |
| [How much earlier does a band react to a growing narrowband fault?](#injected-narrowband-fault) | 2 s against 18 s at the strongest level. At weaker levels stage A never reacts | Measured replay, injected fault |
| [Does the learning band follow a slow drift?](#slow-drift-and-adaptation) | Yes: it absorbs 83 to 100 % of the rise in 3 h and raises no alarm with the default floor | Measured replay, injected drift |
| [Does a fixed reference catch that drift?](#slow-drift-and-adaptation) | Yes: an EWMA warns after 39 to 89 s, with no alarm in 616 s of quiet data | Measured replay, injected drift |
| [Is one band enough for two operating states?](#injected-state-changes) | No: pooled, it misses 4 of 4 small faults. One band per state finds 4 of 4, with 4.5 false episodes per hour | Measured replay, injected states |
| [Can a vibration threshold find track features?](#measured-track-position-replay) | Not alone: 9 of 9 sites cost 1,234 unmatched alarms per hour | Measured replay, one rail pass |
| [What do band energies cost on the node?](#detector-comparison) | 0.3 to 1.0 ms per window once the spectrum exists. The spectrum takes 58 ms (measured) | Calculated |
| [How much memory does a learned channel need?](#memory-for-learned-history) | 337.5 KiB on 2026-12-11. About 49 KiB with today's learned set | Calculated from the code |
| [Is ±16 g enough on an axlebox?](#railway-installation-and-signals) | No: published wheel-flat peaks reach 23.8 to 93.1 g | Literature |

**How to read the evidence**

- **Measured replay:** recordings or public data sets, replayed offline with the scripts in [`scripts/research/`](../../scripts/research/). This is not a test on the device.
- **Calculated:** a formula or cost model for the ESP32-S3 that still needs a measurement on the board.
- **Literature:** published specifications, tests and standards.
- **Proposed:** a setting or test input chosen for this study.
- The samples are small. Read the results as a direction, not as thresholds. [Strength of the evidence](../firmware/fehlererkennung-verbessern.md#how-strong-is-the-evidence)

## What has changed since 2026-12-11

The measurements below are unchanged. These later decisions and changes affect the conclusions:

| Topic | In this report | Since then |
| --- | --- | --- |
| Learned history | 24 h of float32 values, 337.5 KiB per channel | [Hybrid learned set](compact-learned-set.md#recommendation), in the firmware: about 485 KiB for all nine channels including scratch |
| Free PSRAM | 3.1 MB | 5,074 KiB, measured 2026-12-16 over TCP at full rate ([resources](../firmware/ressourcen-und-optimierung.md#full-rate-tcp-resources)) |
| Target application | Continuous monitoring, rail and machines | 2026-12-18: [interval mode](../firmware/intervallbetrieb-und-betriebsarten.md) on a machine, with speed and load inputs on the node. Not implemented. Continuous mode stays for bench and training runs |
| Envelope and order analysis | On the gateway first | Planned [on the node](../firmware/order-analysis-design.md), computed from PSRAM after each measurement |
| Who detects | Node and gateway share the work | 2026-12-21: the node evaluates everything locally. CAN Edge does remote monitoring, long-term evaluation and a return channel for settings and updates ([decision](detection-architecture-review.md#6-recommended-decision), [TODO](../../TODO.md)) |
| Impact trigger | Keep the stage A rule | 2026-12-18: a [rule for recurring impacts](../firmware/impact-threshold-study.md#decision-needed) was chosen as the default. Not in the firmware yet |
| Real bearing data | CITEF and CWRU | Four public data sets with order analysis: [real bearing data](real-bearing-data.md), [improvements](bearing-detection-improvements.md) |

Dated notes repeat the change where it matters in the text.

## Terms used here

- **RMS, peak, kurtosis:** the vibration level, the largest deviation and the spikiness of a 1 s window. Together they are the **time features**. [The nine channels](../firmware/ereigniserkennung.md#1-the-nine-channels)
- **Welch band energy:** the energy of the averaged spectrum inside a chosen frequency band.
- **Carrier:** the high frequency at which a structure rings after each impact. The fault shows in how often the ringing repeats.
- **Envelope:** the outline of the ringing. Its spectrum shows the repetition rate. It is computed by **rectification** (absolute value and low-pass) or with the **Hilbert** transform.
- **EWMA:** a moving average that slowly forgets old values. **CUSUM** adds up small deviations. **Page–Hinkley** does the same against a running mean. **Mann–Kendall** checks whether later values tend to be higher than earlier ones.
- **Mahalanobis distance:** one distance over all features that takes into account which ones usually move together.
- **`q`, `k`, floor:** the quantile, the margin in spreads and the smallest trigger level of the learned band. [Thresholds](../firmware/ereigniserkennung.md#3-the-band-and-its-thresholds)
- **Episode:** neighbouring alarms merged into one. **Unmatched:** outside every marked event. It may still have a real, unmarked cause.
- **Order:** events per shaft or wheel revolution.
- **Axlebox:** the housing of a wheelset bearing. **Bogie:** the frame that carries the wheelsets. **Hunting:** a lateral oscillation of the bogie. **Chainage:** the distance along the track.

The [plain-language page](../firmware/fehlererkennung-verbessern.md#methods-in-plain-words) explains every method with an everyday comparison.

## Recommendation

The recommendations of 2026-12-11, with later decisions as notes:

1. **Keep the local impact trigger and add a few spectral bands in shadow mode** (logged, without alarms). On CITEF's rail-inspired bearing rig a single carrier band flagged all 56 held-out fault windows, the time features 6 of 56. Log a few interpretable band values with the operating context, and keep the event limits while representative runs are collected.
2. **Learn per operating state and keep a separate, fixed health reference.** Continuous stage A absorbed about 83 to 100 % of a slow drift over three hours and raised no alarm with the default RMS floor. Start with one EWMA per state, shown as a health notice. Calibrate its false-alarm rate on service data before it alerts an operator.
3. **Put order tracking, track-position matching and diagnostic labels on CAN Edge first.** Impacts at a varying rate are easier to find with the wheel phase. On two real rail passes, a lower vibration threshold alone gave too many unmatched alarms. Keep raw snippets and match recurrence across wheel turns, vehicles or passes.
4. **Validate the mounting point and the range first for axleboxes.** The IIS3DWB is a candidate for the car body and many bogie measurements. Full-scale wheel-flat tests exceeded ±16 g. Mount a high-range reference accelerometer next to the node on the intended axlebox before choosing the sensor.

> [!NOTE] Later decisions
> - **To 1:** the stage A impact rule raises false events on recurring impacts of varying strength ([known limit](../firmware/baseline-v2-design.md#known-limit-recurring-impacts-of-varying-strength), 2026-12-16). Its replacement, [rule B](../firmware/impact-rule-firmware.md), was chosen on 2026-12-18 and is in the firmware.
> - **To 3:** bearing diagnosis by envelope and order analysis is now planned on the node, which gets its own speed input. Track-position matching still needs data from outside the node.

For a node with only its accelerometer, prioritise local impact capture, selected frequency bands and a fixed health comparison. Use repeating impacts as a hint, and name a cause only when the vibration supports it. [Accelerometer-only operation](#accelerometer-only-operation)

## Baseline and evaluation

**The detector under test.** Stage A computes RMS, peak and kurtosis per axis for each 1 s window. Each of the nine channels learns:

- a center: the median
- a spread: 1.4826 × MAD (median absolute deviation)
- a normal range from `lo` to `hi`: the quantiles 1 − q and q

The upper trigger is `max(hi + k × spread, floor)`. The lower trigger is active only when drops are on, the floor is positive and the center is at or above it. Thresholds are held during an event. Otherwise the continuous mode learns every value inside the end lines. The horizon limits the number of **accepted values per channel**, so it can span more time than its nominal length when windows are excluded. [Design note](../firmware/baseline-v2-design.md#4-definitions) · [Firmware](../../main/monitor.cpp) · [Reference model](../../scripts/events.py)

> [!NOTE] Learned set since the hybrid
> The thresholds are the same today. Up to a horizon of 3,600 values the learned set is still exact. Older hours are now histograms, which moves center, `lo` and `hi` by at most 0.3 % and the spread by at most 4 %. All replays here use the exact set. [Accuracy](compact-learned-set.md#recommendation)

**The signal chain.** The values are **calculated** from the filter and match the firmware constants of 2026-12-22:

- 26.667 kHz is resampled to 10 kHz (Nyquist frequency 5 kHz). The filter passes up to 4.5 kHz and delays by 2.53 ms.
- The Welch spectrum uses 4096 samples, a periodic Hann window and 50 % overlap. Bins are 2.44 Hz apart.
- A segment belongs to the window in which it ends, so neighbouring window scores can share input.
- Only the full profile computes the spectrum. The monitoring profile sends STATS, STATUS and event snippets.

[Node concept](../firmware/sensorknoten-konzept.md#4-signal-chain-26667-khz-to-10-khz) · [Python reference](../../scripts/window_stats.py) · [Processing code](../../main/processing.cpp) · [Spectrum code](../../main/spectrum.cpp)

**How the replays work**

- **Input.** The project parser checks each XYZ recording, including framing and CRC. Some recordings come from a test firmware with an extra *provisional* event notice. It is not part of the firmware. A research adapter accepts it and checks that a confirmed start follows. Raw replays use the stored filter coefficients and the nominal sample time.
- **Decision rule.** Fixed-window comparisons use `events.band_stats` with q = 0.99 and k = 3. They score every threshold decision and then merge neighbouring alarms into episodes.
- **Drift replay.** It models stage A learning, recomputation and hold for one channel. It agreed with the reference model in a focused cross-check.

**Calibration**

- Local comparisons skip window 0 and learn from the next 30 windows, or 59 for the tap recording. The 100 ms peak limits are the exception: they include window 0.
- Added scores have a zero floor in the prototype.
- The bearing rigs use limits relative to each rig's healthy run. The first and last window are left out because of edge effects.
- The rig data are converted to the node's nominal input rate and pass through the project filter. They keep their own amplitude units and use one channel per rig. Clipping, sensor noise and the mounting are not emulated.
- A production calibration would use many more training windows.

**Counting**

- **Hit rate** counts hit intervals per marked interval, or flagged fault windows per evaluated fault window, as stated.
- **Delay** runs from the marker to the end of the first flagged window or chunk.
- **Rig records contain the fault from the start.** Their result is the time to the first flag in a file, not an advance warning.
- **False alarms** are merged episodes per evaluation hour. In the XYZ and rig comparisons a gap of more than 2 s starts a new episode.
- Rates extrapolated from seconds of quiet data are very uncertain.

**Ground truth**

- Tap markers come from the firmware's own events. They stand in for the real impacts. A match runs from 0.1 s before to 1.5 s after a marked start.
- The noise recording used deliberately low thresholds and has no independent truth.
- Rail-VIVID has surveyed sites and its own spatial matching.
- Field recall, field false alarms and the end-to-end notification delay still need measurement.

### Local captures

**Measured.** "Hits" counts found over marked impacts, followed by unmatched episodes.

| Recording | 1 s windows | Recorded events | Stage A window |
| --- | ---: | ---: | --- |
| `stage3-quiet60-20261204.xyz` | 60 | 0 | 0 episodes |
| `stage3-tap-20261204.xyz` | 300 | 10 | 9/10, 3 unmatched |
| `v2a-quiet-70min.xyz` | 4216 | 0 | 0 episodes |
| `prov-quiet-default-120min.xyz` | 7228 | 2 | 2/2, 0 unmatched |
| `prov-noise-150s.xyz` | 150 | 26 | 0 flagged windows |

Three recordings hold continuous raw data, so the other detectors could run on them. The Mahalanobis score uses the time features and four Welch bands per axis.

| Recording | 100 ms peak | Welch bands | Mahalanobis |
| --- | --- | --- | --- |
| `stage3-quiet60` | 0 episodes | 0 episodes | 3 episodes |
| `stage3-tap` | 9/10, 1 unmatched | 10/10, 7 unmatched | 10/10, 8 unmatched |
| `prov-noise-150s` | 0 flagged chunks | 11 flagged windows | 96 flagged windows |

On the tap recording:

| Detector | Unmatched per hour (calculated from 224 s) | Delay after the recorded start (measured) |
| --- | ---: | --- |
| Stage A window | 48.2 | 0.1 to 1.0 s |
| 100 ms peak | 16.1 | 0.1 s |
| Welch bands | 112.5 | 0 to 1.2 s |
| Mahalanobis | 128.6 | 0 to 1.0 s |

The recorded start marks the chunk of the old detector, not the moment of contact. The delays are therefore not the time from contact to the ESP. The 70 min recording passed `events.py check`: all 4216 band groups matched, with no event and no ambiguous decision. [Reference replay](../../scripts/events.py) · [Benchmark](../../scripts/research/replay.py)

### Induced faults on real bearing rigs

**Measured** on held-out records. The four frequency-selective scores gave identical counts, so they share a column: Welch carrier energy, rectified broadband envelope, Hilbert broadband envelope, and rectified envelope at the component bands.

| Record | Stage A-like time features | Each of the four frequency-selective scores |
| --- | --- | --- |
| CITEF, small fault F1 | 4 of 28 windows | 28 of 28 windows |
| CITEF, large fault F4 | 2 of 28 windows | 28 of 28 windows |
| CITEF healthy, 28 s | 1 episode (129/h) | 0 episodes |
| CWRU inner race, ball, outer race | 3 of 3 windows each | 3 of 3 windows each |
| CWRU healthy at 1 HP, 8 s | 1 episode (450/h) | 0 episodes |

![On CITEF's bearing rig, the carrier band flags 56 of 56 fault windows compared with 6 for the time band. On the strongest injected modulation Welch flags at 2 seconds, both envelopes at 3 and Stage A at 18.](figures/bearing-detection.svg)

*Left: the two CITEF fault runs. Right: the injected fault of the [next section](#injected-narrowband-fault) at 0.18 m/s².*

- **No ranking by lead time.** Every method flagged at least one window in each of the two CITEF and three CWRU fault runs. The first flag came at the end of window 2, the first scored window, because the faults were there from the start.
- **CITEF** uses two repeats of the same healthy condition at 500 rpm, one to learn and one to test. The tested carrier of 1.8 to 4.0 kHz is part of the paper's 1.8 to 6.1 kHz band. The component score looks near 45 Hz and its second harmonic. The authors report the rolling-element frequency at 45.03 Hz.
- **CWRU is only a sensitivity check.** It uses the drive-end channel, with training and fault files at 0 HP and a healthy file at 1 HP. At 1797 rpm the published orders give about 107 Hz (outer race), 141 Hz (rolling element) and 162 Hz (inner race). Only 3 windows were available to learn from and 3 to test per fault.

[CITEF data and paper](https://zenodo.org/records/3898942) · [CITEF frequency analysis](https://www.mdpi.com/1424-8220/20/12/3493) · [CWRU fault frequencies](https://engineering.case.edu/bearingdatacenter/bearing-information)

> [!NOTE] More real bearings since 2026-12-21
> A [later test](real-bearing-data.md) ran the envelope order analysis on four public data sets. It found most race faults, but also raised false calls on healthy bearings. A fixed threshold is therefore not enough, and the node needs a healthy reference of its own machine.

### Semi-synthetic narrowband fault, wheel impacts and state changes

These trials add an artificial fault to a real quiet recording. The two raw-data trials add the signal to the native X counts of the 60 s recording, **before** the project filter. Every trial uses the same 30 clean windows to learn and the same background noise. The results are **measured in replay**.

#### Injected narrowband fault

The **proposed** test signal is a 2700 Hz carrier, modulated at 105 Hz with 60 % depth. Its amplitude rises over 27 s. The table shows the seconds from the start of the rise to the first flag. "none" means no flag by the end.

| Final amplitude (m/s²) | Stage A window | Welch 2400–3200 Hz | Welch 2680–2720 Hz | Envelope at 105 Hz, rectified / Hilbert |
| ---: | ---: | ---: | ---: | ---: |
| 0.002 | none | none | none | none / none |
| 0.005 | none | none | 25 | none / none |
| 0.012 | none | 23 | 16 | 25 / 25 |
| 0.030 | none | 9 | 7 | 12 / 16 |
| 0.180 | 18 | 2 | 2 | 3 / 3 |

- The 100 ms peak path never flagged at any amplitude.
- At the strongest level the lead over stage A is 16 s for Welch and 15 s for both envelopes. Below that, stage A never fired, so there is no lead to state.
- The narrow 2680 to 2720 Hz band uses prior knowledge of the injected carrier. In the field the band must be chosen from an independent calibration.
- The envelope columns score 102 to 108 Hz.
- A control run without a fault gave no episode from any score over 29 s. Each fault trial itself has only 1 s of clean data after learning.
- Every threshold came from the same rule, applied to that method's own noise and floor.

#### Injected wheel impacts at a varying rate

The **proposed** signal rings at 1150 Hz once per turn, while the rate rises from about 8 to 20 turns per second. There are three marked intervals. The order score measures the rectified carrier once per turn and gets the exact wheel phase.

| Impact size (m/s²) | Stage A window | Welch carrier band | Order score with exact phase |
| ---: | --- | --- | --- |
| 0.09 | 0 of 3 | 2 of 3, after 4 and 5 s | 3 of 3, after 1 s |
| 0.18 | 0 of 3 | 3 of 3, after 1 s | 3 of 3, after 1 s |
| 0.35 | 3 of 3, after 1 s | 3 of 3, plus 2 unmatched episodes | 3 of 3, no unmatched episode |

At 0.09 m/s² no method gave an unmatched episode in the 10 s outside the marked intervals. The 100 ms peak path found none of these small impacts. A field system does not have the exact phase. It needs a measured phase, or one derived from the speed with a stated uncertainty.

#### Injected state changes

This replay works on the **feature values** of the 70 min quiet recording. Every 90 s the scenario switches between the measured level and four times that RMS and peak on all axes. Kurtosis stays as measured, because uniform scaling does not change it. A second run adds 8 % to the X RMS in four 30 s intervals of the high state. Each state has 90 windows to learn from.

| Fixed reference | False episodes on healthy changes (4036 s) | Small faults found | Unmatched episodes in the fault run (3916 s) |
| --- | ---: | --- | ---: |
| Idle reference used everywhere | 22 (19.62/h) | 4 of 4, but the high state already alarmed | 26 (23.90/h) |
| One reference for both states | 0 | 0 of 4 | 0 |
| One reference per given state | 5 (4.46/h) | 4 of 4, after 1 s each | 5 (4.60/h) |

What follows for the design:

- Train each state through repeated healthy transitions.
- Use separate entry and exit limits (hysteresis) on speed and load.
- Add a transition state or a limited grace period. Record the transition, but do not learn from it.
- When the state is new or out of date, keep the fast alarm and collect evidence with low confidence.

### Slow drift and adaptation

**Measured in semi-synthetic replay.** A linear drift was added to the X RMS of the 70 min quiet recording. Its reference center is 0.049406 m/s².

- The first 2400 windows gave the reference, the next 1200 the trend limits. All 3600 seeded the stage A bands.
- The remaining 616 s were scored once for quiet alarms. They were then repeated to form a three-hour background.
- The drift is given in percent of the reference per hour. A rise of 25 % is the test boundary. It is reached after 9000, 3600 and 900 s at the three rates.

![EWMA warns after 89, 70 and 39 seconds. The adaptive center absorbs about 99–100%, 97% and 83% over one-, ten- and sixty-minute horizons.](figures/drift-warning.svg)

Seconds from the start of the drift to the first warning:

| Detector | +10 %/h | +25 %/h | +100 %/h | Quiet alarms in 616 s |
| --- | ---: | ---: | ---: | ---: |
| Stage A, continuous, default floor, all horizons | none | none | none | 0 |
| Stage A, fixed, default floor 0.1 m/s² | none | none | 3666 | 0 |
| Stage A, fixed, no floor | 766 | 310 | 73 | 0 |
| **Fixed reference, EWMA, 60 s half-life** | **89** | **70** | **39** | **0** |
| Fixed reference, CUSUM | 73 | 44 | 32 | 2 (11.69/h) |
| Page–Hinkley, running mean | 73 | 44 | 32 | 1 (5.84/h) |
| Mann–Kendall ordinal score | 300 | 300 | 300 | 0 |

The lead to the 25 % boundary is the boundary time minus the delay. For the EWMA that is 8911, 3530 and 861 s. The fixed band with its floor warned 2766 s after the boundary at +100 %/h.

**The band follows the fault.** With the default floor, the center took in this share of the injected rise, across the three rates:

| Horizon | Share of the rise absorbed |
| --- | ---: |
| 60 windows | 99.0 to 99.6 % |
| 600 windows | 97.2 to 97.3 % |
| 3600 windows | 83.2 to 83.4 % |

- **Without the floor** the continuous band still missed every combination except one: +100 %/h with 3600 windows, after 73 s, before the center could follow.
- **The floor hides part of the effect.** At 0.1 m/s² it is about twice the quiet RMS, which explains the slow response of the fixed band.
- **The test covers one channel,** the upper RMS trigger. In service, other channels or events can hold the band for longer.

**Why the band cannot catch a ramp (calculated).** Take an ideal linear ramp with slope r, every window accepted, q = 0.99, k = 3 and a full horizon of H seconds:

| Quantity | Position relative to the current value |
| --- | --- |
| Center | rH/2 below |
| `hi` (99 % quantile) | about 0.01rH below |
| Spread | about 0.37rH wide (the MAD is rH/4) |
| Trigger | about **1.10rH above** |
| End line | about 0.55rH above |

The value stays below the end line, so it is always learned, and the trigger moves up with it. The same holds for a full 24 h horizon. The start-up of a 24 h horizon, noise, exclusions and adoption were not part of the three-hour test. [Stage A definitions](../firmware/baseline-v2-design.md#4-definitions) · [Drift prototype](../../scripts/research/trends.py)

> [!NOTE] Corrected on 2026-12-22
> Earlier versions gave 0.732rH for the trigger. That is the value for k = 2. With k = 3 it is 1.10rH. The conclusion does not change.

**Choosing a trend detector**

- **EWMA:** run it against a frozen reference for each healthy operating state.
- **CUSUM:** attractive when the size of a relevant shift is known.
- **Page–Hinkley:** a useful comparison, but its moving mean can follow a slow drift.
- **Mann–Kendall:** the prototype ranks 12 one-minute medians with an ordinal score. A significance test on correlated values needs a modified variance or block resampling.
- The limits are illustrative. No alarm in 616 s says little about the rate in service.

[NIST EWMA](https://www.itl.nist.gov/div898/handbook/pmc/section3/pmc324.htm) · [NIST CUSUM](https://itl.nist.gov/div898/handbook/pmc/section3/pmc323.htm) · [Page, continuous inspection](https://doi.org/10.1093/biomet/41.1-2.100) · [Hamed and Rao](https://doi.org/10.1016/S0022-1694(97)00125-X)

### Measured track-position replay

Rail-VIVID is a controlled field data set with surveyed joints and switches. The replay uses its front axlebox vertical channel: pass `AtoB_20_2` to learn and `AtoB_20_3` to test.

- **Bandwidth:** the source is sampled at 2 kHz with a 500 Hz low-pass (**literature**). The replay therefore covers low-frequency impact energy only. Interpolation provides the project's spectral grid.
- **Learning:** 288 s with 230 usable windows away from the sites. Windows next to a site are left out because Welch segments overlap.
- **Test:** 245 s with nine surveyed sites. Each site and each alarm episode match at most once, within a **proposed** radius of 12.5 m.

![Rail-VIVID site coverage and unmatched alarm rate for three threshold settings, over one 245-second held-out pass.](figures/rail-vivid-tradeoff.svg)

Sites found and unmatched alarms per hour (**measured**, extrapolated from 245 s):

| q / k | Time features | Welch bands |
| --- | --- | --- |
| 0.99 / 3 | 0 of 9, 0/h | 0 of 9, 0/h |
| 0.975 / 1 | 6 of 9, 1058.0/h | 2 of 9, 29.4/h |
| 0.95 / 0 | 9 of 9, 1234.3/h | 7 of 9, 308.6/h |

- At q = 0.95 the alarms came −0.158 to +2.368 s from the GPS passage for the time features and −1.333 to +1.159 s for Welch. GPS uncertainty and the way an episode start is assigned influence these offsets.
- Unmatched alarms can be unlisted track features or duplicates.
- Confirm track features by chainage across passes or wheelsets. Fit limits on surveyed track that includes sections known to be clear.

[Dataset](https://huggingface.co/datasets/saluslab/Rail-VIVID) · [Study and site coordinates](https://pmc.ncbi.nlm.nih.gov/articles/PMC13601582/#T2) · [Spatial replay](../../scripts/research/rail_vivid.py)

## Detector comparison

CPU and memory are **calculated estimates** unless marked as measured. CPU is the added time per 1 s window at 240 MHz. PSRAM access, Wi-Fi and scheduling can make it longer.

| Method | Added CPU per window | Working memory | Place proposed on 2026-12-11 |
| --- | --- | --- | --- |
| Welch band energy | 0.26 to 1.02 ms, if the spectrum exists | under 1 KiB | Node, shadow mode |
| Envelope by rectification | 3 to 6 ms per axis | 8 to 16 KiB | Gateway, later one axis on the node |
| Hilbert envelope | 15 to 25 ms per axis | about 32 KiB | Gateway |
| Order tracking | 0.2 to 2 ms for 1 to 3 orders | under 1 KiB | Gateway |
| One band per state | below 0.1 ms | one learned set per state | Node, state from outside |
| EWMA, CUSUM, Page–Hinkley | below 0.05 ms | tens of bytes per feature | EWMA on the node |
| Mann–Kendall | below 0.1 ms | about 300 B per channel | Gateway |
| Mahalanobis distance | 0.02 to 0.08 ms | about 1.9 KiB per state | Later, fitted off the device |
| Isolation Forest | 0.04 to 0.21 ms for 64 trees | depends on the node count | Gateway |
| One-Class SVM | grows with the support vectors | 8.2 KiB for 100 vectors | Gateway |
| TinyML autoencoder | 0.016 to 0.080 ms, arithmetic only | not measured | After it beats simpler methods |
| Fault-class hints | below 0.1 ms, if the scores exist | not estimated | Gateway |
| Hunting filter | about 0.03 ms per axis | under 16 KiB per axis | Fit with vehicle engineering |

> [!NOTE] Envelope and order analysis on the node
> The interval mode of 2026-12-18 records first and computes afterwards, so these methods no longer compete with the acquisition. The [design note](../firmware/order-analysis-design.md#7-esp32-s3-estimate) estimates about 0.9 s of computing and 0.6 MiB of PSRAM per axis for a 10.65 s window. It uses a finer method than the per-window prototype here.

**Welch band energy**

- Result: 56 of 56 CITEF fault windows against 6 of 56 for stage A. On the track the result depends strongly on the threshold.
- Use: axleboxes and stationary bearing housings. Choose the bands per mount and state.
- Cost: 6147 bin visits × 10 to 40 cycles. In the monitoring profile the spectrum has to be switched on first, which adds its **measured** 58 ms per window. If it stays off, compare with sparse filters.

**Envelope by rectification**

- Result: the same CITEF detection. It flagged the strongest injected fault after 3 s.
- Use: clear evidence of the carrier and the fault rate. It needs an excited resonance and a clean carrier, which changes with mount and speed.
- Cost: four biquad filters at 0.714 ms per 10,000 samples and one 1024-point transform at 0.269 ms give 3.13 ms for the kernels alone. Tables for the transform come on top of the buffers.

**Hilbert envelope and spectral kurtosis**

- Result: Hilbert matched rectification on the small rig tests. Spectral kurtosis and the kurtogram, which search for the most impulsive band, are candidates from the **literature**. Track shocks and switched loads can be impulsive as well.
- Setup: fit on independently labelled runs. Confirm repeatability, harmonics and sidebands.
- Cost: overlapping 4096-point complex transforms. A kurtogram grows with the number of filters and levels.

**Order tracking**

- Result: with the exact synthetic phase it found 3 of 3 weak impacts after 1 s each.
- Use: wheel phase and bearing orders on rail. On machines with variable speed 1×, 2× and blade-pass orders.
- Setup: encoder, speed, and wheel diameter or drive ratio. Show orders together with the confidence of the speed source. Order tracking without a speed signal was not measured here.
- Cost: a 1 kHz envelope at 50 to 150 cycles per sample and order. Long order spectra need more buffers.

**One band per operating state**

- Result: 4 of 4 injected shifts after 1 s, with 4.46 false episodes per hour. An idle-only reference gave 19.62.
- Setup: prefer setpoints from the controller or a measured state. Fit representative transitions, dwell times and an unknown state.
- Cost: comparing is cheap. Separate learned sets dominate the memory.

**EWMA, CUSUM and Page–Hinkley**

- Result: EWMA warned after 39 to 89 s with no quiet alarm. The other two were earlier and raised quiet alarms.
- Setup: show the signed deviation, its persistence and the state. Calibrate half-life, allowance and limits. EWMA suits an on-node health notice once the reference is validated.

**Mann–Kendall**

- Result: 300 s in the drift test. Use it on the gateway for noisy health scores over days.
- Setup: show the slope and the dates of change next to the rank statistic. Account for correlated values and missing context.
- Cost: 66 pair comparisons for 12 medians.

**Mahalanobis distance**

- Result: 10 of 10 taps, but 3 unmatched episodes in 29 s of quiet data. Revisit it per state.
- Setup: report the contributing features. Validate against changes of mount, load and season.
- Cost: 21 features. The memory holds mean, matrix and scales.

**Isolation Forest, One-Class SVM and TinyML**

- None was measured here. New but healthy states can look like faults to all of them.
- Compare them with the per-state band on whole held-out machines, stages and seasons. They need more calibration and explain their verdict less directly.
- Cost of the examples: 64 trees of depth 8 make 512 comparisons at 20 to 100 cycles. An autoencoder 21→8→3→8→21 has 384 weights and multiplications at 10 to 50 cycles. Its runtime library, working memory and preprocessing still need measurements. LiteRT Micro and ESP-DL are the candidates.

**Fault-class hints, hunting and track position**

- Not measured here: the bench recordings have no independent labels for fault classes, and hunting comes from the literature only.
- Give the evidence and allow the answers "unknown" and "ambiguous".
- Track matching found at most 9 of 9 sites on one pass, with too many unmatched alarms. Match route geometry and passes on the gateway.
- Fit bogie axes and the speed gate with vehicle engineering. The hunting estimate is two biquads at 200 Hz and 20 s of history, after a separate anti-alias filter.

### CPU budget

The inputs for this report were **measured** on stage A: 22.4 % of core 1 and 29 ms of monitor time per window (2026-12-11), and 58 ms for the spectrum (2026-12-04). Free memory was 184 KiB of internal heap and 3.1 MB of PSRAM. A run on 2026-12-16 measured 22.8 % of core 1, 166 KiB of heap and 5,074 KiB of PSRAM, at full rate over TCP.

The average load is not the only limit. After a timed wake about 12 ms remain before the sensor FIFO overflows. The heaviest block takes about 3.6 ms. New work on the capture task therefore has to be split by axis and block. Benchmark the FIFO service delay, the busiest block, the peak memory and the p99 latency with Wi-Fi and replay running. [Project profiling](../firmware/ressourcen-und-optimierung.md#3-latency) · [ESP-DSP cycle measurements](https://docs.espressif.com/projects/esp-dsp/en/latest/esp32/esp-dsp-benchmarks.html)

### Memory for learned history

**Calculated** from the array sizes in the code:

| Learned history for 24 h | Float32 ring of 2026-12-11 | Hybrid set in the firmware today |
| --- | ---: | ---: |
| One channel | 337.5 KiB | 49.0 KiB |
| Twelve band channels (four bands × three axes) | 3.96 MiB | 588 KiB |
| Five operating states with nine channels each | 14.8 MiB | 2.15 MiB |

The hybrid needs another 44 KiB of scratch, shared by all channels. With the old ring, twelve band channels did not fit into the free PSRAM. This was the main obstacle on 2026-12-11. The hybrid set removes it. Interval capture competes for the same memory, so the budget still needs a check. [Learned set code](../../main/monitor_learned_set.hpp) · [Compact learned set](compact-learned-set.md) · [Design memory plan](../firmware/baseline-v2-design.md#10-bandwidth-and-memory)

The report's advice was to share and bound the history across states, to use shorter summaries, or to fit compact references on the gateway. The half-precision values (fp16) proposed in the design note would take 168.75 KiB per channel. They were [tested and rejected](compact-learned-set.md#why-fp16-is-worse-than-its-005--suggests).

### Feature and hypothesis design

**Bands**

- On stationary machines use shaft orders for unbalance, alignment and blade passing, where speed and blade count are known. Choose the carrier for bearing envelopes at each mounting point.
- The prototype bands of 10–100, 100–500, 500–1800 and 1800–4000 Hz are broad research features.
- On rail, separate low-frequency car body and bogie motion from the bands of wheel and rail shocks. A published full-scale flat test reports 100–500 Hz, about 1.3 kHz and about 4.8 kHz in its setup. The last lies above the 4.5 kHz pass edge of the node's filter.
- A few diagnostic bands and one narrow line score keep the history bounded.

[Bearing diagnosis tutorial](https://doi.org/10.1016/j.ymssp.2010.07.017) · [Wheel-flat rig](https://www.emerald.com/rs/article/1/1/76/335780/Experimental-study-of-the-wheel-rail-impact-caused) · [Pump vibration analysis](https://vi-institute.org/publications/pump-vibrations-part-2-analysis/)

**Envelope band**

- Use a separate calibration run. Compare how clearly each candidate band shows the rates of the outer race (BPFO), inner race (BPFI), rolling element and cage, with harmonics or sidebands. Geometry and speed determine these rates ([bearing diagnosis](../bearing-diagnosis.md#b-the-geometry-fixes-how-often-per-revolution-each-part-is-hit)).
- An offline kurtogram can propose a band. Check that events recur, to rule out single shocks.
- The prototype's rectifier uses a 400 Hz low-pass before it reduces the rate to 1 kHz. The attenuation is **calculated**: 8.5 dB at the new Nyquist frequency of 500 Hz and 17.3 dB at 650 Hz, which folds back to 350 Hz. Validate this or use a steeper filter in a pilot.
- The Hilbert comparison works on one window at a time, offline, and includes edge effects.

[Fast kurtogram](https://doi.org/10.1016/j.ymssp.2005.12.002) · [Locomotive envelope study](https://www.mdpi.com/1424-8220/18/12/4344)

**State and speed**

- Rail: verified axle speed, brake, traction and mode. Machines: speed, load, product and flow.
- Satellite speed is a weaker source in the open. Account for its age and for wheel slip.
- Without context, follow a stable family of harmonics and give a confidence before assigning an order.
- Grouping by vibration level is exploratory. Freeze it during a suspected fault, or the fault becomes a new healthy state.
- For cyclic load, follow the phase with a cycle-start signal or a running estimate. Use fixed references for amplitude and residuals. A frozen free-running phase causes false notices, and a running estimate [failed on a real compressor](load-cycle-model.md).

[Computed order tracking](https://doi.org/10.1006/mssp.1996.0056) · [Tacholess tracking review](https://doi.org/10.1109/TIM.2019.2902806)

**Evidence for a fault class**

| Observation | Suggests |
| --- | --- |
| High peak, energy across many bands | A shock |
| Repeated carrier bursts at bearing rates | A rolling bearing |
| Sustained radial 1× with a stable phase | Unbalance of a stationary machine |
| Repeated impacts at the same wheel phase | A wheel defect |
| Narrow lateral bogie oscillation that depends on speed and persists on several sensors | Hunting |
| Recurrence at the same chainage on independent passes | A track source |

Store the score, feature, axis, speed confidence, event time and other possible causes. Hold out whole bearings, vehicles, routes and machines before reporting precision or recall per class. [Leakage in bearing classification](https://doi.org/10.1109/ACCESS.2024.3497716) · [Rail hunting case study](https://www.mdpi.com/1424-8220/24/12/4027)

## Accelerometer-only operation

This mode uses only the three axes of the node's accelerometer. All decisions can run locally, without satellite positioning, a speed sensor, a vehicle or plant bus, or a gateway. Its practical goal is to detect changes and keep evidence for a maintenance check. Stationary machines with a repeatable pattern are a good start. On a train, vibration from wheel, track and drivetrain reaches the same sensor, so a cause is harder to name.

- **Strong impact.** The node can detect a short peak and keep the time, axis and raw snippet. It should flag clipping when samples reach the range.
- **Persistent change.** It can compare chosen bands and a smoothed trend with an approved healthy reference. Compare similar vibration patterns, and stop reference learning during alarms or unfamiliar patterns.
- **Possible bearing or wheel fault.** An envelope or repetition score can show short bursts that recur. A strong pattern justifies an inspection. If several sources could explain it, report the pattern and leave the cause open.
- **Estimated rotation rate.** The node can follow a stable frequency and its multiples when they fit one rotating part. If the estimate is weak or ambiguous, report the rotation as unknown and keep the impact and trend checks.
- **Not available:** an independent speed, the absolute position and the track.

**What the replay showed.** The CITEF carrier band flagged 56 of 56 fault windows from acceleration alone, at one fixed operating point. In the wheel-impact replay the order score received the exact injected phase. Published studies have estimated rotation from bearing vibration and from axlebox acceleration under their test conditions. [CITEF results](#induced-faults-on-real-bearing-rigs) · [Impact replay](#injected-wheel-impacts-at-a-varying-rate) · [Bearing analysis without a tachometer](https://www.mdpi.com/1424-8220/13/8/10856) · [Axlebox wheel-flat study](https://doi.org/10.1093/tse/tdaf060)

> [!NOTE] Rotation estimate tested on 2026-12-21
> On four public bearing data sets the speed estimate from vibration was invalid in most records. It does not replace a speed input. [Real bearing data](real-bearing-data.md)

**Proposed on-node sequence**

1. Keep the fast peak path.
2. Add a few bands for the mounting point and an EWMA against a fixed reference.
3. Test for recurrence over several windows. Use an estimated rotation rate only while the pattern stays consistent.

A useful message would be *"Short, regularly spaced impacts are increasing. Check the bearing and its mounting."*

**Proposed test.** Run a stationary machine through start-up, steady operation and load changes, and an axlebox over varied track and speed. Score impact recall, unmatched events, the warning time of the trend, and how often the rotation estimate is available and correct. Independent speed and inspection records serve as the reference. The detector itself gets only acceleration.

## Railway installation and signals

The ranges come from the **literature**. The values in g are **calculated** with standard gravity. The external sources were not checked again on 2026-12-22.

![HS2 measurement ranges of approximately ±1 g at the carbody, ±5.1 g on the bogie and ±102 g on the axlebox. Both published wheel-flat rig peaks are above the IIS3DWB ±16 g limit.](figures/rail-measurement-ranges.svg)

| Location | HS2 measuring range | Range used in a metro study |
| --- | --- | --- |
| Car body | ±10 m/s² (1.0 g), DC to 250 Hz, three axes at both ends | ±5 g, on the floor |
| Bogie | ±50 m/s² (5.1 g), DC to 250 Hz, at given vertical and lateral points | ±18 g, with hunting observed at about 5 Hz |
| Axlebox | ±1000 m/s² (102 g), DC to 500 Hz, vertical | ±100 g |

A full-scale wheel-flat rig recorded axlebox peaks of 913 m/s² (93.1 g) near 35 km/h and 233 m/s² (23.8 g) at 250 km/h.

**What this means for the IIS3DWB**

- **Car body** (ride comfort, pitch, roll, local installation vibration): plausible. Use a small range for resolution, with headroom for shocks. Check orientation, gravity, mounting and the comfort weighting separately.
- **Bogie** (hunting, suspension, transmitted track shocks): full scale and bandwidth cover the HS2 values. Check the mounted accuracy, low-frequency noise, service peaks and the vehicle qualification. Use longer windows and a lateral channel.
- **Axlebox** (bearings, wheel flats, corrugation, joints, crossings): shocks can clip at ±16 g. Use a high-range reference and compare resolution, clipping and mounted response.
- **Bandwidth.** The sensor's −3 dB bandwidth is 6.3 kHz typical and 5 kHz minimum ([datasheet, page 5](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=5)). The largest range is ±16 g ([datasheet, page 1](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=1)). The node's processing passes only up to 4.5 kHz.

[HS2 technical specification p. 172](https://www.gov.uk/government/uploads/system/uploads/attachment_data/file/730116/HS2-HS2-RR-SPE-000-000007_P07_Train_Technical_Specification.pdf#page=173) · [Metro measurements, Table 1 and §3.2](https://www.mdpi.com/1424-8220/24/12/4027) · [Full-scale wheel-flat rig](https://www.emerald.com/rs/article/1/1/76/335780/Experimental-study-of-the-wheel-rail-impact-caused) · [Presets and sensor limits](../firmware/einsatzprofile.md#2-sensor-limits-per-mounting-position)

**Reference sensors (literature)**

- **ADXL1004:** ±500 g, DC to 24 kHz typical at −3 dB. It needs an external converter and an anti-alias filter. [Datasheet p. 3](https://www.analog.com/media/en/technical-documentation/data-sheets/adxl1004.pdf#page=3)
- **PCB 352C04** (IEPE): ±500 g peak, 0.5 Hz to 10 kHz at ±5 %. It needs a conditioner and a data acquisition system. [Product page](https://www.pcb.com/products?m=352C04)

Run them in parallel with the low-noise IIS3DWB at the same validated point, to compare weak bearing signals as well. Record overloads, temperature, contact stiffness and the mounted passband. [Mounting guidance](https://www.pcb.com/resources/technical-information/tips-from-techs/mounting-techniques)

### Standards and thresholds

These notes are **literature** and do not replace the standards. Obtain the valid edition before specifying anything.

- **EN IEC 61373:2026** covers shock and vibration qualification of equipment. Use the vehicle mounting category in the qualification plan. According to DIN the 2026 edition supersedes the older European one. [IEC](https://webstore.iec.ch/en/publication/68999) · [DIN notices](https://www.din.de/resource/blob/1292464/5c8483b447ba772adf43c57a5f65148a/2026-11-bildschirmversion-data.pdf#page=154)
- **EN 14363:2016+A1+A2** assesses running characteristics. A published review describes the simplified lateral stability check at the bogie frame: a band of ±2 Hz around the dominant oscillation, RMS over 100 m with steps of at most 10 m, and an RMS limit of (12 − M/5)/2 m/s² for a bogie mass M in tonnes. Treat this as a reference for the cited case. Agree whether method and limit apply to the vehicle before setting an operating threshold. [DIN listing](https://www.dinmedia.de/de/norm/din-en-14363/357433644) · [Review §2.2 and Table 1](https://www.mdpi.com/1424-8220/24/17/5719)
- **EN 15827:2025** covers engineering, design, validation and maintenance of running gear. **UIC 515-0 and 515-1** cover bogies of passenger trailer cars and their components. Use the applicable documents for the installation. [EN 15827](https://uat-ecommerce.sist.si/catalog/standards/cen/c8227242-b22c-4429-afe7-8318029ed75d/en-15827-2025) · [UIC 515-0](https://shop.uic.org/en/51-running-and-suspension-gear/962-passenger-rolling-stock-trailer-bogies-running-gear.html) · [UIC 515-1](https://shop.uic.org/en/51-running-and-suspension-gear/968-passenger-rolling-stock-trailer-bogies-running-gear-general-provisions-applicable-to-the-components-of-trailers-bogies.html)
- **ISO 20816** rates the vibration severity of stationary machines. Part 3:2026 covers specified industrial machines in steady operation, including some fans and conveyors. Gear and bearing diagnosis is outside its scope. For pumps use the relevant part or ISO 10816-7. A velocity value needs a defined band and a calibrated integration of the acceleration. [ISO 20816-3:2026](https://www.iso.org/standard/89922.html) · [ISO 10816-7](https://www.iso.org/standard/41726.html) · [ISO 20816-7 project](https://www.iso.org/standard/92744.html)

### Wheel flat, hunting and track impact

![A wheel flat produces pulses at the same wheel angle on successive revolutions. A track feature produces pulses at the same track position on successive passes.](figures/wheel-phase-and-track-position.svg)

- **Wheel flat.** Pair each broadband axlebox impact with the wheel angle. Accumulate recurrence and harmonics over several turns while the speed changes. Compare both sides and neighbouring axleboxes. **Calculated example:** a 0.84 m wheel at 100 km/h without slip turns 10.53 times per second, so six turns take 0.57 s. Wear, speed and slip change the rate, so use the real axle rotation where available. [Wheel-flat experiment](https://www.emerald.com/rs/article/1/1/76/335780/Experimental-study-of-the-wheel-rail-impact-caused)
- **Hunting.** Use the signed lateral bogie acceleration, a low-frequency filter or a longer spectrum, a speed gate, matching oscillation on neighbouring sensors and persistence over distance. Start with a **proposed** band of 0.5 to 10 Hz and adjust it on the vehicle. The present bins of 2.44 Hz are too wide at the low end. A 100 m gate takes 3.6 s at 100 km/h (**calculated**), before any delivery delay. Vehicle dynamics specialists should choose the threshold and the validation cases. [Field study](https://www.mdpi.com/1424-8220/24/12/4027)
- **Track impacts and alignment.** Link vertical and lateral evidence with track, chainage, direction, time and position quality. Match across wheelsets by axle spacing and across independent passes. Flag groups near switches separately. An acceleration event only hints at a track cause; track geometry has its own measuring method. Use odometry and a digital map in satellite gaps, and state ambiguous track assignments. [Track geometry scope](https://www.dinmedia.de/en/standard/din-en-13848-1/294080623) · [CLUG localisation](https://digitale-schiene-deutschland.de/en/projects/CLUG)

## Node and CAN Edge

CAN Edge is the application on the gateway (Raspberry Pi). This section is the proposal of 2026-12-11.

> [!NOTE] Decided on 2026-12-21
> The node processes and evaluates everything locally. CAN Edge does remote monitoring and long-term evaluation. A return channel over Wi-Fi for settings, approvals and firmware updates is to be added, so the link will no longer be read-only. Limits computed on the gateway come later, and only if rail needs them. How much CAN Edge has to change is open. [Decision](detection-architecture-review.md#6-recommended-decision) · [TODO](../../TODO.md)

**Context data.** Merge authorised fields from the vehicle bus, or from the controller or drive of a plant, on the gateway. Use the agreed signal names, units and time base.

- **Rail:** axle or vehicle speed, rotation quality or encoder count, wheel diameter with version, braking, traction, slip, direction and door state. Add position, track and confidence, and load or temperature when they shift the baseline.
- **Fixed plant:** speed, pump flow and pressure, motor load and the commanded recipe.

[Gateway plan](../superpowers/plans/2026-12-04-sensor-node-latency-and-can-edge.md#b-first-gateway-slice-from-a-recording) · [Gateway side in the node concept](../firmware/sensorknoten-konzept.md#10-gateway-side-can-edge)

**Who does what**

- **Node:** continuous acquisition, capture quality and clipping, the peak path, event identity, raw data before and after a trigger, and small features that do not depend on the state. It runs the EWMA locally when the reference, the context and the restored settings are reliable. Event metadata has priority over spectrum and raw data.
- **Gateway:** links context by sample time and watches its age and quality. It stores the full health history, fits models, manages reference versions, compares nodes and places, removes duplicates and passes on notifications. It replays late frames at their original time, so they do not distort live trends.
- **Central storage:** long-term comparison, maintenance labels, fleet performance and training of research models. The local trigger and the evidence queue keep working without a connection.

**Time**

- Use the sample index of the event and a time anchor per stream. Give each context value a time, source, validity and age.
- If the node needs live speed, specify a separate versioned input with an expiry time and an unknown state.
- A timestamp error of 10 ms at 250 km/h moves a track match by about 0.69 m (**calculated**).

**Queue and replay**

- The 26 s event ring in PSRAM is an acquisition buffer, not a queue. Add a bounded replay queue that keeps event metadata longer than clips and spectra.
- Use stable device, session and event IDs with an index range, so a repeated transfer does no harm. Replay a limited overlap, remember on the gateway what has arrived, and report gaps explicitly.
- Deleting a clip after confirmed delivery needs a separately agreed acknowledgement protocol. Live events with high priority must be able to pass the backlog.
- Test recovery after an outage, slow clients and simultaneous clips before agreeing on retention. If outages exceed the PSRAM, or data must survive a power loss, check the write endurance. Then use a durable queue on the first connected device with enough storage.

**Calculated** data rates, before framing:

| Data | Size |
| --- | ---: |
| Raw XYZ clip at 10 kHz | 60 kB/s |
| 2 s before the trigger | 120 kB |
| 30 s of continuous raw data | 1.8 MB |
| 30 s of the full laboratory stream (about 195 KiB/s) | about 5.7 MiB |

[Replay and scheduling plan](../superpowers/plans/2026-12-04-sensor-node-latency-and-can-edge.md#c-reduce-the-alarm-delay-and-bound-output-backlog)

## Recommended implementation order

This is the order proposed on 2026-12-11. The current order is in the [TODO](../../TODO.md) and the [interval mode page](../firmware/intervallbetrieb-und-betriebsarten.md#10-order). Stage names follow the [design note](../firmware/baseline-v2-design.md#9-stages-and-acceptance): the fixed health reference is stage C. The brief for this research called it B.

1. **Stage B: adoption and notices.**
   - Follow the design note's tests for pending values and adoption.
   - Add a shadow replay of a few Welch features per mount, with gateway context. Record which state, threshold and feature explained each start.
   - Check that a lasting healthy change produces a noticed adoption, and that a transient or missing context cannot slip into a healthy reference.
2. **Stage C: fixed health reference and persistence.**
   - Freeze a healthy reference per state through an explicit commissioning step.
   - Log the EWMA, and optionally CUSUM, next to the defined ratios. Store the reference version and calibration in NVS (flash settings).
   - Test restart, adoption and offline delivery. The fixed reference and the adaptive band have separate jobs.
3. **Latency plan, package C: deliver the evidence.**
   - Use the plan's provisional event IDs, next-frame priority, bounded backlog, independent output cursors and explicit gap reports.
   - Stress FIFO and queue together with Wi-Fi active. Measure the time from a physical impulse to the decision and to receipt on the Pi under load. Then agree who notifies the operator.
4. **Application pilots.**
   - Run envelopes and speed-synchronous features for an axlebox and a representative stationary machine.
   - Pair triggered clips with scheduled raw windows and speed, so the pilot also sees signals below the trigger. **Calculated example:** a 4 s clip every 10 min is 240 kB, or 0.4 kB/s on average per node before framing.
   - Try the low-rate lateral check for the vehicle and the map-based track matching.
   - Move proven features with bounded cost to the node. Test multivariate and class scores against these simpler baselines on independent machines before they may raise alarms.

> [!NOTE] Done since
> The node saves its settings and the adaptive band in NVS since 2026-12-11 ([saved settings](../firmware/einsatzprofile.md#3-saved-settings-and-band)). Wi-Fi with live TCP output exists, without a replay queue. Stages B and C and provisional event IDs are not in the firmware. Band energies are sent only by an opt-in build (`CONFIG_XYZ_SHADOW_BANDS`).

[Latency plan and Pi measurement](../superpowers/plans/2026-12-04-sensor-node-latency-and-can-edge.md#e-measure-latency-and-scale-on-the-pi)

## Open measurements and decisions

- **Acceleration range.** Which vehicles, bogie positions, wheelsets and operating states set it? Compare noise and overload with a calibrated reference, including curves, switches, braking and wheel slide. Does the sensor band above the 4.5 kHz pass edge matter at those mounts?
- **Context.** Which speed and vehicle fields can CAN Edge read legally and reliably? Measure timestamp accuracy, satellite gaps, signal dropouts, and wheel wear or slip.
- **Labels.** Which failure classes and maintenance labels exist? Obtain healthy and faulty runs with full load and seasonal variation. Hold out whole routes, vehicles and machines, with shared false-alarm targets, before setting operator thresholds.
- **Standards.** Which EN 14363 case, company procedures and tolerances apply to the vehicle and the alert? Obtain the valid edition and agree the acceptance criteria with vehicle engineering.
- **Resources.** How much CPU and contiguous internal memory remain with acquisition, FFT, recomputation and Wi-Fi at once? Measure p95, p99 and maximum latency, FIFO overruns, queue fill and recovery with a slow consumer. Agree on an alert budget per device and an acceptable data loss. The [measurements of 2026-12-16](../firmware/ressourcen-und-optimierung.md#full-rate-tcp-resources) answer part of the load and memory question.

## Data sources and reproduction

The recordings and public data sets are **not in the repository**, so the check of 2026-12-22 did not rerun the replays. It compared the numbers with the scripts and with each other, recomputed the formulas, and ran the unit tests of the research scripts, which passed. The original measurements used Python 3.11, NumPy 2.4.6 and SciPy 1.17.1.

| Source | Used here for | Licence |
| --- | --- | --- |
| Local XYZ recordings | Taps, quiet and noise runs, background for injected faults | Internal |
| UPM CITEF bearing database | Seeded rolling-element faults | CC BY 4.0 |
| CWRU Bearing Data Center | Sensitivity check | No explicit licence found on the official pages |
| Rail-VIVID, Salus Lab | Track-position replay | CC BY 4.0 for the data |
| Paderborn University | Source comparison only | CC BY-NC 4.0, non-commercial |
| IMS / NASA | Source comparison only | Terms of the depositor to be verified |
| FEMTO / PRONOSTIA | Source comparison only | Original licence not verified |
| DLR/AIT OnboardEU | Checked for suitability | CC BY 4.0 |

**Used in the replays**

- **CITEF** (Soto-Ocampo et al.): 40 kHz, published and checked in the file metadata. Channel `Rod_1`, 30 s at 500 rpm, healthy repeats F0 R1 and R2, seeded faults F1 and F4. The checksums of the four files matched the publisher's. Download `03_500_S1_RE_F0_R1.mat`, `06_500_S1_RE_F0_R2.mat`, `12_500_S1_RE_F1_R1.mat` and `42_500_S1_RE_F4_R2.mat` from [Zenodo](https://zenodo.org/records/3898942). [README p. 1](https://zenodo.org/records/3898942/files/READ_ME.pdf?download=1#page=1)
- **CWRU:** 48 kHz drive-end files with seeded defects of 0.007 inch at 0 HP. CWRU publishes the rate of the fault files; Smith and Randall document the rate of the normal files. For local analysis only. Files `97.mat`, `98.mat`, `109.mat`, `122.mat` and `135.mat`. [Normal](https://engineering.case.edu/bearingdatacenter/normal-baseline-data) · [Faults](https://engineering.case.edu/bearingdatacenter/48k-drive-end-bearing-fault-data) · [Smith and Randall](https://doi.org/10.1016/j.ymssp.2015.04.021)
- **Rail-VIVID:** 2 kHz train passes with a 500 Hz low-pass at the source, six vertical channels and GPS. Channel 2 of two passes from A to B. The paper has separate terms. [AtoB_20_2.csv](https://huggingface.co/datasets/saluslab/Rail-VIVID/resolve/main/AtoB_20_2/AtoB_20_2.csv) · [AtoB_20_3.csv](https://huggingface.co/datasets/saluslab/Rail-VIVID/resolve/main/AtoB_20_3/AtoB_20_3.csv) · [Dataset](https://huggingface.co/datasets/saluslab/Rail-VIVID)

**Looked at, not replayed here**

- **Paderborn:** 64 kHz housing acceleration in recordings of 4 s, seeded and real damage. Contact the source for commercial use. The [later study](real-bearing-data.md) replays part of it. [University data and terms](https://mb.uni-paderborn.de/en/kat/research/bearing-datacenter) · [Test design p. 7](https://mb.uni-paderborn.de/fileadmin-mb/kat/PDF/Veroeffentlichungen/20160703_PHME16_CM_bearing.pdf#page=7)
- **IMS / NASA:** nominal 20 kHz, 20,480 points per snapshot, run to failure. NASA marks the access as public, cites U.S. government-works terms and credits the University of Cincinnati IMS. Verify the terms before redistribution. [NASA IMS dataset](https://data.nasa.gov/dataset/ims-bearings)
- **FEMTO / PRONOSTIA:** 25.6 kHz, 0.1 s every 10 s, suited to long trends. Public download. [NASA repository](https://www.nasa.gov/intelligent-systems-division/discovery-and-systems-health/pcoe/pcoe-data-set-repository/#toc-10-femto-bearing) · [PRONOSTIA paper p. 3](https://publiweb.femto-st.fr/tntnet/entries/1528/documents/author/data#page=3)
- **OnboardEU:** 4 kHz, checked against the timestamps in `Y617_3285050.h5`. Tram axlebox XYZ in service, with position, speed and surveyed corrugation. A follow-up data set with two passes was inspected. [Zenodo and terms](https://zenodo.org/records/16980643)

**The gap.** No openly licensed raw field data with confirmed wheel flats or hunting was verified for replay. CITEF is a small rig whose bearing was chosen to resemble railway axlebox bearings. Rail-VIVID gives measured track evidence. Own field measurements must cover the missing labels.

**Rerun.** Put the downloads in a folder outside the repository. Run from the repository root:

```text
python -m pip install numpy scipy
python -m unittest discover -s tests
python -m scripts.research.replay --captures PATH_TO_XYZ --citef PATH_TO_CITEF --cwru PATH_TO_CWRU --out PATH_OUTSIDE_REPO/detection-scores.json
python -m scripts.research.rail_vivid PATH_TO/AtoB_20_2.csv PATH_TO/AtoB_20_3.csv
python -m scripts.research.rail_vivid PATH_TO/AtoB_20_2.csv PATH_TO/AtoB_20_3.csv --quantile .975 --k 1
python -m scripts.research.rail_vivid PATH_TO/AtoB_20_2.csv PATH_TO/AtoB_20_3.csv --quantile .95 --k 0
```

### Additional method references

- Welch's averaged spectrum and its lower estimation variance. [Welch, 1967](https://doi.org/10.1109/TAU.1967.1161901)
- Covariance shrinkage, tree isolation and one-class novelty detection. [Ledoit and Wolf](https://doi.org/10.1016/S0047-259X(03)00096-4) · [Isolation Forest](https://doi.org/10.1109/ICDM.2008.17) · [One-Class SVM](https://doi.org/10.1162/089976601750264965)
- Microcontroller runtimes and model constraints. [LiteRT for Microcontrollers](https://developers.google.com/edge/litert/microcontrollers/overview) · [Espressif TFLite Micro](https://developer.espressif.com/workshops/esp-tflite-micro/introduction/) · [ESP-DL](https://docs.espressif.com/projects/esp-dl/en/latest/getting_started/readme.html)
