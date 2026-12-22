# How the sensor node detects faults

[Project overview](../README.md) · [Event detection](firmware/ereigniserkennung.md) · [Bearing diagnosis at a glance](bearing-diagnosis.md) · [Impact rule, explained](firmware/impact-threshold-explained.md) · [Interval mode](firmware/intervallbetrieb-und-betriebsarten.md)

> **Status, 2026-12-21.** This page is an overview for readers who are new to the project and takes 5 to 10 minutes. Every layer below is marked **in firmware**, **on a branch** or **research only**; a prototype on a branch has code there that is not yet used for detection. Most accuracy numbers come from simulations or from replays of recordings in Python, and the [quality table](#how-good-is-it) says which. **Our own sensor has not measured a damaged bearing or a real machine yet;** the bearing diagnosis has been tested on public recordings of damaged bearings from lab test rigs.

## In short

- **Before**, a sensor on a data acquisition board sent raw samples to the Raspberry Pi. CAN Edge, the gateway application on the Pi, computed a few level values per second and wrote them to a database. A person compared the curves with fixed limits and decided whether something was wrong.
- **Now** the sensor node judges the vibration itself. It computes nine values per second, **learns what normal looks like for this machine**, starts an **event** when a value leaves its learned band and keeps the **raw signal around the event** as evidence.
- **Three more layers are on the way.** A rule for machines that knock anyway (**rule B**) is on a branch. Naming the **damaged bearing part** and spotting **slow wear** against a fixed healthy reference are research prototypes in Python, with first C++ building blocks on a branch.
- **The goal is a compact result with a reason**: not "the RMS is high", but "outer race suspect, here is the clip". Today the node sends its values, events and raw clips. In the planned interval mode it sends one result per measurement cycle instead of a stream.
- **How good is it?** On the bench a quiet sensor gave no event in 70 min, but 12 peak events of unknown cause in 24 h. The bearing diagnosis finds weak faults in simulation and most inner and outer race faults on public lab recordings of damaged bearings, but it also raises suspects on many healthy bearings there. The test on real machines is still open: the historical data of Herr Kabelitz, or a prototype on a machine.

## Before and now

![Two panels. Before: a sensor on a DAQ board sends raw samples to CAN Edge on the Pi, which computes RMS, kurtosis and min/max every second for a database and dashboard with fixed limits; a person reads the curves and decides. Now: the node computes features, learns its normal and records events with raw clips in the firmware; rule B, bearing diagnosis and slow wear are on a branch or research. Today the node sends events and raw clips; a compact result is planned, and the CAN Edge input is in progress. A person gets a reason and the raw clip.](assets/fault-detection/before-and-now.svg)

*Figure 1. Solid boxes are in the firmware on `main`. Dashed boxes are on a branch or research only.*

| | Before | Now |
| --- | --- | --- |
| **Where the computing happens** | On the Pi. The DAQ board (an MCC 172 for IEPE sensors) delivers raw samples only ([reference systems](firmware/sensorknoten-konzept.md#2-reference-systems)) | On the node, an ESP32-S3 with an IIS3DWB acceleration sensor ([data path](firmware/datenpfad-und-verarbeitung.md)) |
| **What is computed** | Per 1 s window: mean, min, max, RMS and kurtosis, plus an amplitude and an envelope spectrum at a set interval | Per 1 s window and axis: RMS, peak and kurtosis, nine values in all ([nine channels](firmware/ereigniserkennung.md#1-the-nine-channels)) |
| **What "normal" means** | A fixed limit that a person sets on the dashboard | A band the node **learns** from this machine, per value ([band](firmware/ereigniserkennung.md#3-the-band-and-its-thresholds)) |
| **What happens at a crossing** | Nothing is kept: CAN Edge captures raw data on a threshold for some inputs, but not for this DAQ input | An **event** with the value, the band and **10 kHz raw data** from up to 10 s before the trigger ([events](firmware/ereigniserkennung.md#5-events)) |
| **Who is told** | Nobody automatically. CAN Edge has no notification channel ([plan, package B](superpowers/plans/2026-12-04-sensor-node-latency-and-can-edge.md#b-first-gateway-slice-from-a-recording)) | Still open. The node sends events; the CAN Edge input for them is in progress, and what happens next is to be decided with the CAN Edge owners |
| **Which part is damaged** | Not answered | Planned: the node names the suspect bearing part (research, [layer 4](#4-which-bearing-part-is-damaged)) |

**How we got here:**

| Date | Step |
| --- | --- |
| 2026-12-02 | The node computes RMS, peak and kurtosis itself ([concept, stages](firmware/sensorknoten-konzept.md#11-stages)) and gets a first learned baseline with events and raw clips (stage 3). Its trigger sat `k` = 6 spreads above a 24 h median of minute medians ([stage 3 baseline](firmware/sensorknoten-konzept.md#53-baseline-and-trigger)) |
| 2026-12-11 | **Stage A** replaces it: a band learned from single windows, adjustable learning time, saved in flash ([baseline v2](firmware/baseline-v2-design.md#9-stages-and-acceptance)) |
| 2026-12-14 | Python prototype of a fixed health reference with trend detectors (branch `research/stage-c-prototype`) |
| 2026-12-18 | Impact threshold study: **rule B decided** as the default. Bearing diagnosis study. **Interval mode** agreed as the target application ([changes of that day](research/2026-12-18-changes.md)) |
| 2026-12-19 | Rule B ported to the firmware on branch `feature/impact-rule-b` |

## The detection layers

![A staircase of five cards: 1 features (how strong, how spiky; in firmware), 2 learned band (unusual for this machine; in firmware), 3 rule B (knocking anyway, but worse; on a branch), 4 bearing parts (which part is damaged; research only), 5 health trend (slowly getting worse; prototype on a branch).](assets/fault-detection/detection-ladder.svg)

*Figure 2. Each layer builds on the one below and answers a question that the lower layer cannot.*

### 1. Signal features: how strong, how spiky?

**Status: in firmware** since 2026-12-02.

![A schematic acceleration signal and the three features computed from it: RMS for the vibration strength, peak for the largest value and kurtosis for impulsiveness. Three features per axis and three axes give nine values per one-second window.](assets/hybrid-merkmale.svg)

*Figure 3. Reused from the [hybrid learned set explainer](research/hybrid-lernset.md).*

The sensor measures acceleration on three axes, X, Y and Z, at 26.667 kHz. The node converts it to exactly 10 kHz and cuts it into **windows** of 1 s. For each window and axis it computes three numbers:

| Feature | What it looks at in the data | What it means on a machine |
| --- | --- | --- |
| **RMS** | The average strength of the vibration over the second, after removing gravity | Overall energy. Rises with imbalance, looseness or wear; falls when the machine stops |
| **Peak** | The largest deviation within the second | A short knock that hardly moves the RMS of a whole second shows here |
| **Kurtosis** | How spiky the signal is, regardless of its strength. About 3 for random noise, 1.5 for a pure sine, much higher when short impacts stand out | Bearing damage often shows here first |

- **What it catches:** nothing by itself. These nine numbers are the raw material for the layers above.
- **What it can't:** a whole second is a coarse summary. A weak bearing fault that rings in one narrow frequency band hardly changes any of the three ([research, question 1](firmware/fehlererkennung-verbessern.md#1-can-a-bearing-fault-hide-from-rms-peak-and-kurtosis)).

### 2. Learned band and events: is this unusual for this machine?

**Status: in firmware** since 2026-12-11 (stage A). Accepted on the bench with a still sensor; the knock check failed and the stop check is still open ([acceptance](firmware/baseline-v2-design.md#9-stages-and-acceptance)).

![One channel over 60 windows. A slow load cycle stays inside the normal range between lo and hi and is learned. Two windows above the trigger start an event, which ends after two quiet windows.](assets/band-thresholds.svg)

*Figure 4. One channel, its learned band and its four threshold lines. Reused from [event detection](firmware/ereigniserkennung.md#3-the-band-and-its-thresholds).*

**What it looks at:** each of the nine values on its own. During a **learning time** (default 1 h, adjustable from 30 s to 7 days) the node collects the values and works out, per value:

- a **normal range** from `lo` to `hi`, the 1 % and 99 % quantiles: 98 % of the learned values lie inside it,
- a **spread**, a robust measure of how much the values scatter,
- a **trigger** line: `hi` plus 3 spreads, but never below a minimum (the floor, for example 0.1 m/s² for RMS).

**What it catches:**

- **Sudden changes.** A value above the trigger starts an **event**. A value far below the band starts a **drop event**, for example when the machine stops.
- **Short knocks.** A fast path checks the peak of every 100 ms piece as well, because one second can smooth out a short impact.
- **Evidence.** The node keeps the last 26 s of the 10 kHz signal in memory. An event sends 2 s before the trigger (up to 10 s) until its end, so the moment before the fault is in the clip.
- **Slow normal changes.** A slow load cycle stays inside the band and is learned. In the default `continuous` mode the band keeps learning, so a machine whose normal level drifts slowly does not cause endless events.

**What it can't:**

- **A machine that knocks anyway.** If impacts of varying strength recur, every knock a little harder than the learned ones starts an event: 14 events in 135 armed windows on the bench ([known limit](firmware/baseline-v2-design.md#known-limit-recurring-impacts-of-varying-strength)). Layer 3 is meant to fix this: in a replay of the same recording it gave 0 events.
- **Slow wear.** Because the band keeps learning, it follows a fault that grows slowly. In replays it absorbed 83–100 % of an injected slow growth and, with the default RMS floor, raised no alarm ([research, question 2](firmware/fehlererkennung-verbessern.md#2-does-a-slowly-worsening-machine-look-normal)). Layer 5 is meant to fix this.
- **The cause.** An event says "unusual", not "outer race damage".

Presets set the band for a mounting position in one step: `machine` for stationary machines and three rail presets with wider bands ([presets](firmware/einsatzprofile.md#1-presets)).

### 3. Recurring impacts and sustained rise: knocking anyway, but worse?

**Status: on a branch.** Owner decision of 2026-12-18: **option B is the default** for slowly developing damage, configurable per preset ([decision](firmware/impact-threshold-study.md#decision-needed)). The firmware port is on branch `feature/impact-rule-b` (2026-12-19), not merged. On the board it was only checked on a quiet bench (30 min armed, 0 events); the impact lines themselves still need a vibration source at the sensor. The rail presets keep stage A until a vehicle recording exists.

![Peak of every window of a synthetic knock-like run over 420 s. In the 5 armed minutes the stage A line sits just above most knocks, and 9 knocks start events. The line of the new rule sits between 7 and 14 m/s² and starts no event.](firmware/figures/impact-threshold/knock-timeline.svg)

*Figure 5. A synthetic machine that knocks every 3.1 s. Stage A fires at every harder knock; rule B does not. Reused from the [impact rule explainer](firmware/impact-threshold-explained.md#2-why-recurring-impacts-of-varying-strength-break-it).*

**What it looks at:** the learned values of each channel, split into two groups. Values far above the usual level (more than 6 spreads above the center) form the **impact cluster**, the knocks. The rest is the **body**, the quiet windows between them. Rule B describes how much the knocks vary and puts the impact trigger **4 standard deviations above the typical knock**. A second test, the **sustained rise**, watches the body: if the level stays above the body trigger for at least 2 windows longer in a row than the longest run seen while learning, an event starts ([how the rule works](firmware/impact-threshold-explained.md#3-how-the-new-rule-works)).

**What it catches:**

- **Real changes on a knocking machine.** The usual knocks no longer cause events: 0.015 false events per hour in simulation, against 40 to 143 per hour for stage A. The simulation judged three channels; a node judges nine, so its rates can be up to three times higher.
- **A level that rises underneath the knocks:** found in 24 of 24 simulated runs.
- **A fault that grows in steps.** It keeps reporting impacts above the learned ones. In a study case, impacts that grew from 1 to 10 m/s² started events from 4.5 m/s² on ([rejected third version](firmware/impact-threshold-explained.md#6-the-rejected-third-version)).
- **On a quiet machine nothing changes.** Without a group of knocks, the rule keeps the stage A lines.

**What it can't:**

- **Small single impacts on a knocking machine.** Once knocks are learned, a single new impact must be 5 to 20 times the typical knock to be noticed, where stage A needs 1.5 to 3 times ([trade-off](firmware/impact-threshold-explained.md#7-the-trade-off-false-events-against-sensitivity)).
- **A rare new group of harder knocks** (1 to 5 % of them) gives 0 to 38 events per hour without end. This is a documented limit: rule B fails visibly rather than silently.

<details>
<summary>The four options the owner chose from</summary>

| Option | In one line |
| --- | --- |
| A. Stage A as before | Most sensitive, but 61–62 false events per hour on a knocking machine |
| **B. Rule B, `z` = 4 (default)** | 0–0.06 false events per hour; single impacts from 5 to 20 times the typical knock |
| C'. Same rule, `z` = 3 | More sensitive, about one false event per hour |
| D. Settings only (`quantile 99.9`, `k` 10) | No new code, about seven false events per hour |

Numbers with 1 h of learning, from the [decision table](firmware/impact-threshold-explained.md#8-the-decision-options-a-to-d).

</details>

### 4. Which bearing part is damaged?

**Status: research only.** A Python prototype and its study are on `main` ([bearing diagnosis at a glance](bearing-diagnosis.md)); the bearing verdict is not in the firmware. Revised rules for other bearing types (package R), the [test on real damaged bearings](research/real-bearing-data.md) and the [follow-up improvements](research/bearing-detection-improvements.md) were merged on 2026-12-21. One building block, a C++ envelope module (D4), is on branch `feature/xyz-setup`; it is compiled but not wired into monitoring. The firmware port is estimated at about 34 days of work including package R, which is done, and needs a speed sensor on the node.

![Three panels with a synthetic outer race fault: the raw acceleration, in which the impacts hide; the envelope of the 2–4 kHz band with one pulse per impact; the envelope order spectrum with lines at 3.6, 7.2 and 10.8.](assets/bearing/envelope-chain.svg)

*Figure 6. From raw signal to the fingerprint of an outer race fault. Reused from [bearing diagnosis, step (c)](bearing-diagnosis.md#c-envelope-and-order-spectrum-make-the-rate-visible).*

**What it looks at:** a damaged spot makes the bearing **tick**. Every time a ball rolls over it there is a short impact, and each bearing part has its **own rate per shaft revolution**: on the study's default bearing 3.6 impacts per revolution for the outer race, 5.4 for the inner race, 4.8 for a rolling element and 0.4 for the cage. The node:

1. filters one axis around a structural resonance (2–4 kHz assumed) and takes the **envelope**, the height of the ringing, which rises once per impact,
2. uses a **speed pulse** (one per revolution is enough) to measure the envelope per shaft angle instead of per second, so that a changing speed does not blur the result,
3. looks for lines at each part's rate in this **order spectrum** and names the part whose pattern of lines is present as the **suspect**.

One measurement window lasts 10.65 s. The method is explained step by step in [bearing diagnosis, section 1](bearing-diagnosis.md#1-from-vibration-to-a-damaged-part-in-four-steps).

**What it catches:** in simulation, weak faults that layers 1 to 3 do not see. On the study's default bearing, an even train of **0.02 g** impacts (about 0.2 m/s²) on the outer race, inner race or rolling elements was found in every valid 10.65 s window, and the part was named correctly. 3 of 20 windows were rejected as invalid for missing speed pulses, and a rolling element fault inside a narrow load zone needs 0.08 g. On public recordings of real damaged bearings, with a measured speed, it found most inner and outer race faults (Paderborn, CC BY-NC: 79 and 74 of 80), but few ball and no cage faults, and healthy bearings raised false calls in every data set ([real-data results](bearing-diagnosis.md#34-real-damaged-bearings-four-public-data-sets)).

**What it can't:**

- **Work without setup.** It needs the speed pulse and the bearing geometry of the measuring point.
- **Say where or how large.** It names a part, not the place on the race, which ball, or the size of the damage.
- **Every bearing type equally well.** If a bearing's rate lies close to a whole multiple of the shaft speed, looseness can look like a bearing fault. Package R cut wrong names on nine simulated geometries from 1,127 to 166 of 5,670 windows and flags the risky types ([other geometries](bearing-diagnosis.md#33-other-bearing-geometries-in-simulation-package-r)).
- **Stay quiet on every healthy bearing yet.** On the public lab data healthy bearings raised suspects (up to 19 of 20 on one data set). An alarm on a rise over a healthy level learned on the machine is the planned fix, to be tried on machine data ([improvements](bearing-diagnosis.md#35-what-the-improvements-change)).
- **Hear very early faults.** The sensor is useful up to about 6 kHz, so faults that ring at 10–30 kHz are out of reach.

A simpler step in the same direction: **frequency band energies**, the vibration energy in a few fixed bands per axis. On a public bearing rig one such band flagged 56 of 56 fault windows where stage A with the time features of layer 1 flagged 6 ([research](firmware/fehlererkennung-verbessern.md#1-can-a-bearing-fault-hide-from-rms-peak-and-kurtosis)). Band values exist as an opt-in on branch `feature/xyz-setup`; they are not yet used for detection.

### 5. Slow trends against a fixed health reference: slowly getting worse?

**Status: prototype on a branch.** The design calls it stage C ([reference and health](firmware/baseline-v2-design.md#6-reference-and-health)). A Python prototype is on branch `research/stage-c-prototype` (2026-12-14). A C++ module with a fixed health reference and EWMA and CUSUM detectors (D2) was merged into branch `feature/xyz-setup` but is not wired into live monitoring.

![Warning delay after drift onset for three drift rates: EWMA against a frozen reference warns after 39 to 89 seconds, while the adaptive band center absorbs 83 to 100 percent of the drift.](research/figures/drift-warning.svg)

*Figure 7. Drifts of +10 to +100 % per hour injected into a short quiet recording. The learning band follows them, a frozen reference does not. On a real 24 h recording the warning comes later, see below. Reused from the [detection research](firmware/fehlererkennung-verbessern.md#2-does-a-slowly-worsening-machine-look-normal).*

**What it looks at:** the same nine values, but against a **reference that never learns by itself**. It is frozen at the end of the first learning, or when an operator confirms a healthy state, for example after maintenance. Two slow detectors compare every window with it: an **EWMA**, a slowly forgetting average, and a **CUSUM**, which adds up small lasting deviations. Think of a walker on a gentle slope: comparing each step with the previous one, they never notice the climb; comparing with the starting point, they do.

**What it catches:** slow wear that layer 2 learns as normal. In the prototype's replays a step of +30 % gave a notice after 56–60 s, and a linear doubling within 24 h after 2.9–4.8 h. Quiet recordings gave 0 notices in 51 h.

**What it can't:**

- **Tell wear from a normal change of the machine.** A new load or speed also moves the values. One reference per operating state is the planned answer, and it needs the speed and load inputs.
- **React to small changes.** The quiet sensor itself drifted by about +9 % (X) and +12 % (Y) RMS in 24 h on the bench, so the prototype reports only from +20 %. That limit must be set again from field recordings.

## One example walked through

Imagine a fan whose outer race gets a small spot that grows over weeks. The figure shows how each layer is expected to react. It is an illustration built from the simulations and replays above, not a measurement.

![Schematic timeline in four phases: learn, tiny impacts, growing slowly, strong impacts. Features look normal, creep up, then peak and kurtosis jump. The learned band stays silent while the fault is tiny and while it follows the slow rise, then raises events with raw clips. Rule B raises events once fault impacts stand out. Bearing diagnosis reports an outer race suspect from the first tiny impacts. The health trend stays below its limit, then gives a drift notice that stays.](assets/fault-detection/growing-fault-example.svg)

*Figure 8. Schematic. The legend shows which layer reports the fault.*

1. **Commissioning.** The node learns for an hour (default). Layer 2 learns its band, layer 5 freezes its reference, and for layer 4 the bearing geometry and the speed pulse are configured.
2. **Tiny impacts.** The spot makes impacts of a few hundredths of a g, 3.6 per shaft revolution. RMS, peak and kurtosis barely move, so layers 2, 3 and 5 stay silent. **Layer 4 already names the outer race**: in simulation it found 0.02 g impacts in every valid 10.65 s window on its default bearing, provided a speed pulse is present and the housing rings in the analysed band.
3. **Growing slowly.** The values creep up. Layer 2 learns the slow rise as the new normal and stays silent. **Layer 5 raises a drift notice** once the rise passes its limit (+20 % in the prototype). Layer 4 keeps naming the outer race. Its score is a contrast, not a size, so it does not say how large the damage is.
4. **Strong impacts.** Peak and kurtosis jump. **Layer 2 starts events** with raw clips. On a machine that knocks anyway, layer 3 ignores the usual knocks and **reports the fault impacts once they stand out**, a few times above the typical knock.

Today only layers 1 and 2 run on the node. With them alone, the fault would be reported in phase 4, and only if it grows fast enough not to be learned. That is why layers 4 and 5 are the next big steps. The [diagnosis demo](diagnosis-demo.md) plays 24 simulated cycles of exactly this case on a 3D bearing.

## How good is it

"Bench" means a measurement on the real node; "replay" means a Python model fed with recordings or public data; "simulation" means synthetic data; "public lab data" means recordings of real damaged bearings on test rigs, not our sensor. There are no results from a real machine yet.

| Question | Result | Kind and conditions |
| --- | --- | --- |
| Does a quiet sensor stay quiet? (layer 2) | **0 events** in 70 min; an added impact of 0.4 m/s² is detected | Bench recording, replayed ([explainer, section 1](firmware/impact-threshold-explained.md#1-what-stage-a-does)) |
| A full day at rest (layer 2) | 12 peak events in 24 h, causes not known. The device and its replay agreed in all 86,741 windows | Bench, `machine` preset ([visualization brief, section 3](research/fault-detection-visualization-brief.md#3-current-limits-and-bench-results)) |
| Hand knocks every 3 s (layers 2 and 3) | Stage A **14 events** in 135 armed windows, rule B **0** | Bench, 2026-12-16: the 14 events came from the device; rule B was only replayed on the recording. The only real impact data |
| False events on a knocking machine (layer 3) | Stage A 40 to 143 per hour, rule B **0.015 per hour** (10 in 666 run-hours) | Simulation, three channels instead of nine ([study](firmware/impact-threshold-study.md#in-short)) |
| Smallest single impact detected | Quiet machine **0.4 m/s²** (both rules). Knocks of 1 m/s² learned: stage A 1.5 to 3, rule B **5 to 20 m/s²** | Simulation and bench recordings |
| Level rise underneath knocks (layer 3) | **24 of 24** runs | Simulation |
| Slow growth (layer 2 versus 5) | Learning band absorbs **83–100 %**, no RMS alarm at the default floor. Fixed reference + EWMA warns after **39–89 s** | Replay of a short quiet recording with drifts of +10 to +100 % per hour ([research](firmware/fehlererkennung-verbessern.md#2-does-a-slowly-worsening-machine-look-normal)). The stage C row below is closer to a field node |
| Stage C prototype (layer 5) | +30 % step: notice after **56–60 s**. Doubling in 24 h: after **2.9–4.8 h**. Quiet: **0 notices in 51 h** | Replay of quiet recordings including a 24 h run, with injected drift; branch `research/stage-c-prototype` |
| Weak bearing fault on a public rig | One frequency band **56 of 56** fault windows, time features **6 of 56** | Replay of public rig data, not our sensor |
| Bearing fault of 0.02 g (layer 4) | Outer race, inner race, rolling element: **17 of 17** valid windows each (3 of 20 invalid). Cage needs **0.08 g** | Simulation over bench noise, default bearing, even impact train, 10.65 s window, speed ramp ([accuracy](bearing-diagnosis.md#32-bearing-diagnosis-in-simulation-found-wrong-part-healthy)) |
| Wrong part named (layer 4) | **0 of 1,064** held-out windows on the default bearing, 3 of 9,300 in the other tables; 166 of 5,670 on nine geometries with package R | Simulation; package R merged on 2026-12-21 |
| Alarm on a healthy bearing (layer 4) | **0 of 464** windows, highest score 12.3 dB against the 16 dB threshold | Simulation, bench noise only; did not hold on real bearings (next row) |
| Real damaged bearings (layer 4) | Inner race 2 of 2, 12 of 12, 10 of 10; outer race 3 of 3, 0 of 12, 7 of 10 (CWRU, Ottawa, UORED); Paderborn (CC BY-NC) 74 and 79 of 80. Ball and cage mostly missed. Healthy false calls 1 of 1, 1 of 12, 19 of 20 and 40 of 80 | Public lab data, speed measured or from the file ([real-bearing test](research/real-bearing-data.md), [results](bearing-diagnosis.md#34-real-damaged-bearings-four-public-data-sets)) |
| Factory machines (layer 4) | Healthy: **0 of 421** race alarms on three machines, records of 1.3 to 2 s. Damaged races: 7 of 9 reported 4 to 116 days before the bearing change, 6 of them in a lower band. A pump's ball fault: hint in 6 of 23 | Public pulp mill data, nine machines, not our sensor ([factory test](research/factory-bearing-data.md)) |
| Adopted improvements (layer 4) | Paderborn (CC BY-NC) healthy false calls 18 → **0 of 40**, inner ring named alone 30 → 35 of 40; UORED and CWRU false calls unchanged | Public lab data, held-out records; the Paderborn gain is one 100 Hz line on one bearing ([improvements](research/bearing-detection-improvements.md)) |

**In plain words:** the node learns its machine, starts events with evidence and, on paper, can tell which bearing part is failing and notice slow wear. Who is notified of an event is still open. The parts that matter most for early warning (layers 4 and 5) are still prototypes, and every positive result so far comes from a simulation, a replay or public data. There healthy bearings often raised a suspect on lab rigs, but not on three factory machines. [How sure can we be](bearing-diagnosis.md#38-how-sure-can-we-be) lists the confidence of each statement.

**What would confirm it:** the about ten years of historical acceleration data from Herr Kabelitz as the first test on target machines, and a test rig with a shaft and seeded bearing faults. That data comes from other sensors, and its format and usage rights are still being clarified.

## Where to read more

| To learn … | Read |
| --- | --- |
| How the firmware detects events today | [Event detection](firmware/ereigniserkennung.md) and the [baseline v2 design](firmware/baseline-v2-design.md) |
| Why recurring impacts needed a new rule, and the options | [Impact rule, explained](firmware/impact-threshold-explained.md) and the [study](firmware/impact-threshold-study.md) |
| How a damaged bearing part is named | [Bearing diagnosis at a glance](bearing-diagnosis.md) and [order analysis, explained](firmware/order-analysis-explained.md) |
| Which faults the band can miss and what the research found | [Improving fault detection](firmware/fehlererkennung-verbessern.md) and the [full report](research/detection-improvements.md) |
| How detection fits into measuring in intervals with sleep | [Interval mode and operating modes](firmware/intervallbetrieb-und-betriebsarten.md#3-the-measurement-cycle) |
| Who keeps baselines and raw data: node, gateway or server | [Detection architecture](firmware/detection-architecture.md) and its [review](research/detection-architecture-review.md#6-recommended-decision) |
| All detection figures of 2026-12-18 in one table | [What changed on 2026-12-18](research/2026-12-18-changes.md#10-how-good-is-fault-detection-now) |
| How other products detect faults | [Competitor comparison](competitor-comparison.md) and the [competitor analysis](research/competitor-analysis-sensor-node.md) |
| What it looks like | [Live view](live-view.md) (events on real data) and the [diagnosis demo](diagnosis-demo.md) (bearing results on a 3D model) |

> [!NOTE]
> **Glossary**
>
> - **Window:** one second of the 10 kHz signal. The node computes its features per window.
> - **RMS, peak, kurtosis:** strength, largest deviation and spikiness of the vibration in one window ([layer 1](#1-signal-features-how-strong-how-spiky)).
> - **Channel:** one feature on one axis, for example X RMS. The node judges nine.
> - **Band:** the learned normal range of a channel, with a trigger line above it ([layer 2](#2-learned-band-and-events-is-this-unusual-for-this-machine)).
> - **Spread:** a robust measure of how much the learned values scatter: 1.4826 times the median absolute deviation.
> - **Quantile:** the value below which a given share of the learned values lies. `hi` is the 99 % quantile.
> - **Event:** the node's report that a channel left its band, with the raw signal around it.
> - **Raw clip:** the 10 kHz signal of an event, including the seconds before the trigger.
> - **Rule B:** the rule for recurring impacts of varying strength, an impact cluster line 4 standard deviations above the typical knock plus a sustained-rise test ([layer 3](#3-recurring-impacts-and-sustained-rise-knocking-anyway-but-worse)).
> - **Envelope:** the height of the ringing after filtering around a resonance. It rises once per bearing impact.
> - **Order:** events per shaft revolution. Bearing parts are told apart by their order.
> - **Health reference:** a frozen picture of the healthy machine that never learns by itself ([layer 5](#5-slow-trends-against-a-fixed-health-reference-slowly-getting-worse)).
> - **EWMA, CUSUM:** two cheap detectors for slow, lasting changes against the reference.
> - **Cycle result:** the planned record the node sends after each measurement in interval mode.
> - **CAN Edge:** the gateway application on a Raspberry Pi that receives, stores and shows the data.
> - **Preset:** a set of detection settings for one mounting position, such as `machine` or `rail-bogie`.
