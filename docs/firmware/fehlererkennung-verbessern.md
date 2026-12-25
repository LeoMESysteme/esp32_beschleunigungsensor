# Improving fault detection: what the research shows

[Project overview](../../README.md) · [How fault detection works](../fault-detection.md) · [Event detection](ereigniserkennung.md) · [Baseline v2 design](baseline-v2-design.md) · [Deployment profiles](einsatzprofile.md) · [Optimisation catalogue](optimierungen.md) · [Full research report](../research/detection-improvements.md)

**Status, 2026-12-25: research of 2026-12-11 with the project's assessment.** Of the recommendations, the smaller learned set is in the firmware. Frequency-band energies are sent only by an opt-in build. The health reference with its slow trend is compiled but not connected.

The node reports sudden changes well. Which faults does it miss, and what would help? This page explains the answers of the [detection research report](../research/detection-improvements.md) without assuming knowledge of signal processing, and records what the project takes from them. The report stays the detailed reference with all numbers, sources and scripts.

> [!NOTE] What changed since this research
>
> - **The memory problem is solved.** The [hybrid learned set](../research/hybrid-lernset.md) needs 49 KiB per channel instead of 337.5 KiB. Twelve band channels would take about 588 KiB, and 4,176 KiB of PSRAM are free (2026-12-24).
> - **The target is interval mode since 2026-12-18.** The node measures every 10 min to 1 h, reads speed and load itself and diagnoses bearings itself. Envelope analysis and order tracking are therefore planned **on the node**, not on the gateway ([interval mode](intervallbetrieb-und-betriebsarten.md), [bearing diagnosis](../bearing-diagnosis.md)).
> - **On 2026-12-21 the split was decided:** the node evaluates everything locally, the gateway monitors remotely and keeps the history ([detection architecture](detection-architecture.md)).
> - **Knocking machines** get their own rule ([rule B](impact-threshold-explained.md)), chosen on 2026-12-18 and in the firmware since.

**In short:**

- **The node catches sudden changes well,** but it can miss two kinds of fault: a weak fault that hides in one frequency band, and a fault that grows so slowly that the learning band follows it.
- **Slow drift is the most important finding.** The continuous band absorbed 83–100 % of a slowly growing fault and never alarmed. A frozen health reference with a smoothed trend (EWMA) caught the same drift after 39–89 s. This is design stage C.
- **A few frequency-band energies** found a real bearing fault that the time features mostly missed: 56 of 56 fault windows against 6 of 56. Add them as extra channels, first in shadow mode (logged, no alarms).
- **Memory, not CPU, limited new channels** at the time. The smaller learned set removed that limit.
- **The research put heavier methods on the gateway** (CAN Edge on the Raspberry Pi): envelope analysis, order tracking, track-position matching and fault-class hints. For machines the first two are now planned on the node.
- **Not now:** Mahalanobis distance, Isolation Forest, One-Class SVM and TinyML on the node.
- **The samples are small.** The results show a direction, not ready-made thresholds.

## What the node detects today

Every second the node computes RMS, peak and kurtosis for each axis and compares these nine values with a learned band. A value outside the band starts an event with raw data. By default the band keeps learning, so it follows slow changes. The spectrum is computed only in the full profile and is not used for detection. [Event detection](ereigniserkennung.md) has the exact rules.

## The four questions the research asked

### 1. Can a bearing fault hide from RMS, peak and kurtosis?

A damaged bearing makes a tiny click each time a ball rolls over the damage. Each click makes the housing ring briefly at its own high natural frequency, a few kHz. The clicks are weak next to the rest of the vibration, so the RMS of a whole second hardly moves. Inside the narrow band around that ringing frequency, however, the energy rises clearly.

![On CITEF's bearing rig, the carrier band flags 56 of 56 fault windows compared with 6 for the time band. On the strongest injected modulation Welch flags at 2 seconds, both envelopes at 3 and Stage A at 18.](../research/figures/bearing-detection.svg)

- **Real bearing rig (CITEF).** One frequency band around the ringing flagged all 56 fault windows of two seeded-fault runs. The stage A time features flagged 6 of 56.
- **Simulated fault on a real quiet recording.** A weak modulated 2700 Hz signal was added before the project filter. At the strongest setting, the band energy flagged after 2 s, the envelope methods after 3 s and stage A after 18 s. At weaker settings stage A never flagged.
- **Limit.** The rig faults are present from the first second, so the test shows sensitivity, not early warning. [Report: bearing rigs](../research/detection-improvements.md#induced-faults-on-real-bearing-rigs)

### 2. Does a slowly worsening machine look normal?

The continuous band learns every value inside its end lines. If a value creeps up a little each hour, every new value is only slightly above the last, so it is learned. The band moves up with the fault. Think of a walker on a gentle slope who only compares each step with the previous one: they never notice the climb.

![EWMA warns after 89, 70 and 39 seconds. The adaptive center absorbs about 99–100%, 97% and 83% over one-, ten- and sixty-minute horizons.](../research/figures/drift-warning.svg)

- **Continuous stage A** absorbed 83–100 % of the injected growth into its center over three hours, depending on the horizon, and raised no alarm with the default RMS floor.
- **A frozen reference with an EWMA** (a slowly forgetting average, see [methods](#methods-in-plain-words)) warned after 39–89 s, with no alarm in 616 s of quiet data.
- **CUSUM and Page–Hinkley** warned earlier, after 32–73 s, but raised 2 and 1 alarms in the same quiet data.
- **Why the band cannot catch up.** For a steady ramp, the report calculates that the trigger stays about 1.1 × slope × horizon above the current value at the default margin of 3 spreads. The trigger moves up as fast as the value, so the value never reaches it.
- **Limit.** The background was a still bench recording whose RMS barely varies. On a running machine the noise is larger, and the warning will come later. [Report: slow drift](../research/detection-improvements.md#slow-drift-and-adaptation)

This is why the [design note](baseline-v2-design.md#2-concept-two-baselines-with-different-jobs) has two baselines: an adaptive band for sudden changes and a reference that never learns by itself.

### 3. What happens when the machine changes its operating state?

A pump at idle and at full load, or a train at a standstill and at 100 km/h, vibrate very differently. Both states are normal. One band for both is either wide and blind, or it alarms at every change. The research replayed 70 min of quiet data that switched every 90 s between the measured level and four times that level, and hid four small faults in the high state.

| Reference | False alarm episodes on healthy changes | Small faults found |
| --- | ---: | --- |
| Idle reference used everywhere | 22 in 4036 s (19.6/h) | 4/4, but only because the whole high state already alarmed |
| One band for both states | 0 | 0/4 |
| One reference per state | 5 in 4036 s (4.5/h) | 4/4, after 1 s each |

One reference per state works best, but the node must know the state. That needs a signal from outside: speed from the vehicle bus, or load from the machine control. The remaining false alarms came at the transitions, so the report suggests hysteresis and a short grace period after each change. [Report: state changes](../research/detection-improvements.md#semi-synthetic-narrowband-fault-wheel-impacts-and-state-changes) · [Planned operating states](einsatzprofile.md#4-planned-operating-states-and-context)

### 4. What is special about rail vehicles?

**Mounting position.** The car body, the bogie and the axlebox see very different levels. The report cites the HS2 train specification: measuring ranges of about ±1 g on the car body, ±5.1 g on the bogie and ±102 g at the axlebox. A full-scale wheel-flat rig measured axlebox peaks of 23.8 g to 93.1 g. The IIS3DWB ends at ±16 g ([datasheet, page 1](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=1)).

![HS2 measurement ranges of approximately ±1 g at the carbody, ±5.1 g on the bogie and ±102 g on the axlebox. Both published wheel-flat rig peaks are above the IIS3DWB ±16 g limit.](../research/figures/rail-measurement-ranges.svg)

**Range and resolution.** A smaller range resolves finer steps: 0.061 mg per count at ±2 g against 0.488 mg at ±16 g ([datasheet, page 5](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=5)). Our presets use ±8 g on the car body and ±16 g on the bogie. That is generous next to the HS2 figures, so the range is an [open point](einsatzprofile.md#5-open-points).

**Wheel flat or track feature?** Both produce short impacts. They differ in what the impacts line up with:

![A wheel flat produces pulses at the same wheel angle on successive revolutions. A track feature produces pulses at the same track position on successive passes.](../research/figures/wheel-phase-and-track-position.svg)

- A **wheel flat** hits once per wheel turn. With a 0.84 m wheel at 100 km/h that is about 10.5 times per second. Telling it apart needs the wheel speed or angle.
- A **track feature**, such as a joint or a switch, hits at the same place on every pass. Telling it apart needs the position.
- On one real rail pass (Rail-VIVID), a threshold low enough to hit all 9 surveyed sites also gave about 1234 unmatched alarms per hour. A vibration threshold alone is not a track alarm. Matching across passes belongs on the gateway. [Report: track position](../research/detection-improvements.md#measured-track-position-replay)

## Methods in plain words

Costs are the report's **calculated** estimates for the ESP32-S3 at 240 MHz, per 1 s window, unless marked measured. "Gateway" means CAN Edge on the Raspberry Pi. The last column is the recommendation of 2026-12-11; envelope and order tracking are now planned on the node.

| Method | What it does | Everyday analogy | Cost on the ESP32-S3 | Where it belongs |
| --- | --- | --- | --- | --- |
| **Welch band energy** | Sums the spectrum over a few chosen frequency bands and treats each sum as a channel | A graphic equalizer: a faint whistle shows in one bar while the total volume stays the same | 0.3–1 ms if the spectrum exists. The spectrum itself costs 58 ms (measured 2026-12-04) | Node, first in shadow mode |
| **Envelope (rectification)** | Filters the ringing band, takes the absolute value and smooths it, so the rhythm of the clicks appears | Hearing a dripping tap in a running shower by listening to how the hiss pulses | About 3–6 ms per axis, 8–16 KiB buffers | Gateway first, later maybe one axis on the node |
| **Hilbert envelope** | A more exact way to get the same envelope, using a complex FFT | Tracing the outline of a wave with a smooth pen instead of joining the dots | About 15–25 ms per axis, about 32 KiB | Gateway |
| **Spectral kurtosis** | Searches for the frequency band in which the signal is most spiky, to choose the envelope band | Turning a radio dial to where the clicks stand out most | Grows with the number of filters and levels | Gateway, offline for band choice |
| **Order tracking** | Measures per turn of the wheel or shaft instead of per second | A cyclist's cadence: per pedal turn the rhythm stays the same at any speed | 0.2–2 ms, under 1 KiB, plus a speed or angle source | Gateway, needs speed |
| **EWMA** | A slowly forgetting average of each channel, compared with a frozen healthy reference | A smoothed thermometer reading compared with the value on the day of commissioning | Below 0.05 ms, tens of bytes per channel | Node, with stage C |
| **CUSUM** | Adds up small deviations above an allowance and alarms when the sum is large | A piggy bank: every slightly high value drops in a coin | Like EWMA | Gateway comparison; node only after calibration |
| **Page–Hinkley** | Like CUSUM, but measured against a running mean | The same piggy bank, compared with a moving target | Like EWMA | Gateway comparison |
| **Mann–Kendall** | Counts whether later values are more often higher than earlier ones | Asking "did things get worse more often than better?" | Below 0.1 ms, about 300 B per channel | Gateway, for trends over days |
| **Mahalanobis distance** | One distance over all features that knows which ones usually move together | A tall, very light person is unusual, although height and weight are each normal | 0.02–0.08 ms, about 1.9 KiB per state | Not now |
| **Isolation Forest / One-Class SVM** | Learn the shape of normal data and score how far a new point lies outside it | How many yes/no questions it takes to single someone out of a crowd; or a fence around a flock | 0.04–0.21 ms for a small forest; SVM about 8 KiB and up | Not now |
| **TinyML autoencoder** | A tiny neural network learns to copy normal feature patterns; a poor copy means "unfamiliar" | A student who can only redraw pictures they have seen before | Arithmetic below 0.1 ms; runtime and memory unmeasured | Not now |

<details>
<summary>Why a frequency band reveals what RMS hides</summary>

RMS adds up the energy of all frequencies from 0 to 5 kHz. A bearing click that rings at 2.7 kHz adds very little to that total, because the machine's normal vibration is much stronger. The Welch spectrum already splits the signal into 2.44 Hz bins ([data path](datenpfad-und-verarbeitung.md)). Summing the bins between, for example, 2400 and 3200 Hz gives one number that rises clearly when the bearing starts ringing. That number can be learned with the same band, quantiles and trigger as RMS today.

The hard part is choosing the band. The ringing frequency depends on the housing and the mounting point, and it changes with speed and load. The research used broad prototype bands (10–100, 100–500, 500–1800 and 1800–4000 Hz) and, on the rig, a band known from the paper. On a real machine, the band must be chosen from a calibration run at that mounting point.

</details>

<details>
<summary>Envelope analysis step by step</summary>

1. **Band-pass** the signal around the ringing frequency. Everything else is removed.
2. **Rectify:** take the absolute value. The ringing now becomes a series of bumps, one per click.
3. **Low-pass and decimate:** smooth the bumps into a slow curve, the envelope, and keep fewer samples.
4. **Spectrum of the envelope:** the click rate shows up as a peak, for example near 45 Hz for the rolling element on the CITEF rig.

The click rate depends on the bearing geometry and the shaft speed. This is why envelope analysis and order tracking belong together, and why both need a speed signal. [Bearing diagnosis](../bearing-diagnosis.md) shows the whole chain with figures.

</details>

<details>
<summary>EWMA, CUSUM and Page–Hinkley compared</summary>

All three watch one channel for a lasting shift and cost almost nothing to compute. They differ in how they trade speed for false alarms:

- **EWMA** smooths the values with a half-life (60 s in the test). Single outliers barely move it, so it stays quiet; a lasting shift moves it steadily.
- **CUSUM** accumulates every excess above an allowance. It reacts faster to a shift of known size, but noise also accumulates.
- **Page–Hinkley** works like CUSUM against a running mean. It can follow very slow drift, which is a weakness for health monitoring.

In the drift test CUSUM and Page–Hinkley warned earlier but raised quiet alarms; EWMA did not. The report therefore proposes EWMA as the on-node health notice and keeps CUSUM as an option once the size of a relevant shift is known.

</details>

<details>
<summary>Why the multivariate and machine-learning methods wait</summary>

- **Mahalanobis** found all 10 taps in one recording, but raised 3 false episodes in 29 s of quiet data.
- **Isolation Forest, One-Class SVM and TinyML** were not measured at all in this study.
- All of them learn what "normal" looks like from many features at once. A new but healthy state, such as a new product or a new track, looks just as unusual to them as a fault. They need much more labelled data than we have, and they explain their verdict less clearly than a single band.
- They become interesting once the simple baselines run in the field and there is data from several machines to compare against.

</details>

## How strong is the evidence

The report labels every number:

| Label | Meaning | Example |
| --- | --- | --- |
| **Measured** | Offline replay of real recordings or public datasets with the Python scripts in `scripts/research/`. Not a test on the device | CITEF 56/56, EWMA 39–89 s |
| **Calculated** | A formula or cost model for the ESP32-S3, still to be measured on the board | 3–6 ms per envelope |
| **Literature** | Published specifications, tests and standards | HS2 ranges, wheel-flat peaks of 24–93 g |
| **Proposed** | A setting or test input chosen for the study | The 2700 Hz test signal, the 12.5 m match radius |

The samples are small:

| Source | Size | What it can show |
| --- | --- | --- |
| CITEF bearing rig | 28 fault windows per run, 2 runs, 28 s healthy | One frequency band sees a seeded fault that time features miss |
| CWRU bearing rig | 3 evaluated windows per fault file, 8 s healthy | A sensitivity check, nothing more |
| Rail-VIVID | One held-out pass of 245 s with 9 surveyed sites | How the hit rate and false alarms trade off on one pass |
| Quiet controls | 29 s to 616 s for most comparisons | Whether a method is obviously too nervous |
| Injected faults | All on one 60 s quiet bench recording | How methods compare on the same background |

What this means:

- **False-alarm rates are extrapolated.** Zero alarms in 616 s still allows up to about 17 alarms per hour at 95 % confidence (calculated with the rule of three: 3 / 616 s).
- **The external rigs are not our sensor.** They are single-channel, without the IIS3DWB's noise, mounting or clipping.
- **Rail-VIVID is far from our signal chain.** It samples at 2 kHz with a 500 Hz low-pass; the node works at 10 kHz up to 4.5 kHz.
- **No field data with labelled wheel flats or hunting** was found for replay.
- **Use the results for direction, not thresholds.** They show which methods are worth building. The numbers for `k`, floors, half-lives and band limits must come from our own recordings.

The work is careful within these limits: every result names its data, its counting rule and its script, and the [reproduction section](../research/detection-improvements.md#data-sources-and-reproduction) lists how to rerun it.

## Our assessment

### Adopt, in this order

1. **A fixed health reference per operating state plus an EWMA trend (design stage C).** This is the most important finding for us. The continuous band absorbed 83–100 % of a slowly growing fault within hours and never alarmed, so a slowly worsening machine would look normal. A frozen, approved reference with an EWMA health notice caught the same drift after 39–89 s, without alarms in the quiet data. The [design note](baseline-v2-design.md#6-reference-and-health) already plans the reference; its health ratio warns only at 2.0 (RMS +100 %). Add the EWMA notice to it.
2. **A few frequency-band energies as extra channels, first in shadow mode.** They are logged and shown, but raise no alarms until real recordings set their thresholds. On the CITEF rig a single carrier band flagged 56/56 fault windows against 6/56 for the time features.
   - **Prototype (2026-12-16):** [band energies in shadow mode](../research/band-energy-shadow.md) has the band edges per preset, the replay, a frame format and a firmware plan. Single bands drift more than RMS, so stage C needs a wider limit for them.
   - **CPU is fine.** The monitoring profile must then compute the spectrum: 58 ms per window, about 6 points of core 1 (measured 2026-12-04). Core 1 measured 22.8 % with the full profile over TCP on 2026-12-16, and that already includes the spectrum. [CPU time](ressourcen-und-optimierung.md#2-cpu-time-on-core-1)
   - **Memory is no longer the blocker.** Twelve band channels (four bands × three axes) need about 588 KiB with the hybrid learned set. With the float32 history of 2026-12-11 it would have been about 4 MiB, more than was free.
3. **Axlebox: confirm with a high-g reference sensor.** Published axlebox peaks of 24–93 g confirm the warning in the `rail-axlebox` preset. Mount a high-range reference sensor next to the node at the intended position before choosing the sensor. [Sensor limits](einsatzprofile.md#2-sensor-limits-per-mounting-position)

### Try on the gateway first

*Assessment of 2026-12-11. For machines in interval mode, envelope analysis and order tracking are now planned on the node.*

Envelope analysis, order tracking (needs speed or wheel phase from the vehicle), track-position matching across passes, and fault-class hypotheses ("short, regular impacts: check the bearing"). The gateway has the speed, the position, the storage and the CPU. A method moves to the node only when it has proven useful there and its CPU and memory cost is bounded.

```mermaid
flowchart LR
    subgraph node["Sensor node (ESP32-S3)"]
        A["Window features<br/>RMS, peak, kurtosis"] --> B["Adaptive band<br/>events with raw data"]
        P["Fast 100 ms peak"] --> B
        S["Band energies<br/>next, shadow mode"] -.-> R
        A -.-> R["Fixed reference + EWMA<br/>stage C"]
    end
    subgraph gw["Gateway (CAN Edge on the Pi)"]
        E["Envelope analysis"]
        O["Order tracking"]
        T["Track position<br/>across passes"]
        H["Fault-class hints"]
        L["Long trends, history"]
    end
    V["Vehicle bus or PLC<br/>speed, position, load"] --> gw
    B -->|"events and raw clips"| gw
    R -.->|"health notices"| gw
    gw -.->|"proven and bounded"| node
```

The figure shows the split of 2026-12-11. Dashed lines are planned additions. The gateway side as a whole is still being built ([plan, package B](../superpowers/plans/2026-12-04-sensor-node-latency-and-can-edge.md#b-first-gateway-slice-from-a-recording)).

### Not now

Mahalanobis distance, Isolation Forest, One-Class SVM and TinyML on the node. They were either unmeasured or too nervous in the small tests (Mahalanobis: 3 false episodes in 29 s of quiet data). Revisit them on the gateway once the simple baselines run on real data.

## What this changes in the plan

- **Stage C gets high priority.** The reference and an EWMA health notice protect against the drift blind spot. The stage C acceptance in the [design](baseline-v2-design.md#9-stages-and-acceptance) also expects adoption notices from stage B, so build B and C together or split the reference and EWMA part out of C. The research report's own numbering differs in one place ([it says so](../research/detection-improvements.md#recommended-implementation-order)); this project follows the design note.
- **Shrink the learned set before adding channels: done.** The firmware uses the [hybrid learned set](../research/hybrid-lernset.md) instead of the fp16 ring first planned.
- **Compute the spectrum in the monitoring profile** once band channels exist. Today that profile skips it.
- **Plan a high-g reference sensor for axleboxes** before any axlebox deployment. [Deployment profiles, open points](einsatzprofile.md#5-open-points)
- **Gateway work in CAN Edge:** track matching across passes and fault hints for rail, after the first gateway slice from a recording. Envelope and order tracking moved to the node. [Gateway plan, package B](../superpowers/plans/2026-12-04-sensor-node-latency-and-can-edge.md#b-first-gateway-slice-from-a-recording) · [Concept, gateway side](sensorknoten-konzept.md#10-gateway-side-can-edge)
- **Revisit the preset ranges** after the first vehicle recordings, and note the 2026 edition of EN IEC 61373. [Deployment profiles, open points](einsatzprofile.md#5-open-points)

The order of the next work packages is kept in the [project TODO](../../TODO.md).

## Further reading

- [Full research report](../research/detection-improvements.md): every table, the detector comparison with costs, railway standards, the node/gateway split and the reproduction steps
- [Event detection](ereigniserkennung.md): what the node does today
- [Baseline v2 design](baseline-v2-design.md): stages A, B and C
- [Deployment profiles](einsatzprofile.md): presets and rail mounting positions
- [Optimisation catalogue](optimierungen.md) and [modularity](modularitaet.md): where memory and new channels come from
