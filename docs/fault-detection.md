# How the sensor node detects faults

[Project overview](../README.md) · [Event detection](firmware/ereigniserkennung.md) · [Bearing diagnosis at a glance](bearing-diagnosis.md) · [Impact rule, explained](firmware/impact-threshold-explained.md) · [Interval mode](firmware/intervallbetrieb-und-betriebsarten.md) · [Glossary](#glossary)

**Status, 2026-12-25: layers 1 to 3 of 5 are in the firmware. Layer 4 runs there on trial, when switched on by hand. Layer 5 is compiled but not connected. No real machine has been measured yet.**

This page explains in 5 to 10 minutes how the node decides that something is wrong, what it can do today, what is only planned, and how good each part is. It needs no signal processing background. Exact rules, settings and formulas are on the linked pages.

## In short

- **The node judges the vibration itself.** It computes nine values per second, learns what is normal for this machine and starts an **event** when a value leaves the learned range. It keeps the raw signal around the event as evidence.
- **An event says "unusual", not "broken".** An event never names a cause.
- **Three more layers go further.** One is for machines that knock anyway (rule B, in the firmware). One names the damaged bearing part (on trial, changes no trigger). One spots slow wear (not connected yet).
- **The biggest gap today is slow wear.** The learned range follows a fault that grows slowly, so nothing is reported ([layer 5](#5-slow-trends-against-a-fixed-health-reference-slowly-getting-worse)).
- **The evidence comes from the bench, simulations and public lab recordings.** A quiet sensor gave no event in 70 min, but 12 peak events of unknown cause in 24 h. The bearing diagnosis finds many race faults on public recordings, but also suspects many healthy bearings ([all results](#how-good-is-it)).

| Layer | Question it answers | State |
| --- | --- | --- |
| [1. Signal features](#1-signal-features-how-strong-how-spiky) | How strong and how spiky is the vibration? | **In the firmware** |
| [2. Learned band and events](#2-learned-band-and-events-is-this-unusual-for-this-machine) | Is this unusual for this machine? | **In the firmware** |
| [3. Rule B for recurring impacts](#3-recurring-impacts-and-sustained-rise-knocking-anyway-but-worse) | It knocks anyway, but is it getting worse? | **In the firmware**, on in the preset `machine` |
| [4. Bearing diagnosis](#4-which-bearing-part-is-damaged) | Which bearing part is damaged? | On trial, off after every start |
| [5. Health reference](#5-slow-trends-against-a-fixed-health-reference-slowly-getting-worse) | Is it slowly getting worse? | Compiled, not connected |

## Before and now

![Two panels. Before: a sensor on a DAQ board sends raw samples to CAN Edge on the Pi, which computes RMS, kurtosis and min/max every second for a database and dashboard with fixed limits; a person reads the curves and decides. Now: the node computes features, learns its normal and records events with raw clips; rule B for knocking machines is in the firmware too. The bearing diagnosis is on trial and slow wear is not connected. Today the node sends events and raw clips, and a compact result only during the trial, and the CAN Edge input is in progress. A person gets a reason and the raw clip.](assets/fault-detection/before-and-now.svg)

*Figure 1. Solid boxes are in the firmware. Dashed boxes are on trial, not connected or in progress.*

| | Before | Now |
| --- | --- | --- |
| **Where the computing happens** | On the Pi. The DAQ board (an MCC 172 for IEPE sensors) delivers raw samples only ([reference systems](firmware/sensorknoten-konzept.md#2-reference-systems)) | On the node, an ESP32-S3 with an IIS3DWB acceleration sensor ([data path](firmware/datenpfad-und-verarbeitung.md)) |
| **What is computed** | Per 1 s window: mean, min, max, RMS and kurtosis, plus an amplitude and an envelope spectrum at a set interval | Per 1 s window and axis: RMS, peak and kurtosis, nine values in all ([nine channels](firmware/ereigniserkennung.md#1-the-nine-channels)) |
| **What "normal" means** | A fixed limit that a person sets on the dashboard | A band the node **learns** from this machine, per value ([band](firmware/ereigniserkennung.md#3-the-band-and-its-thresholds)) |
| **What happens at a crossing** | Nothing is kept: CAN Edge captures raw data on a threshold for some inputs, but not for this DAQ input | An **event** with the value, the band and **10 kHz raw data** from up to 10 s before the trigger ([events](firmware/ereigniserkennung.md#5-events)) |
| **Who is told** | Nobody automatically. CAN Edge has no notification channel ([plan, package B](superpowers/plans/2026-12-04-sensor-node-latency-and-can-edge.md#b-first-gateway-slice-from-a-recording)) | Still open. The node sends events; the CAN Edge input for them is in progress, and what happens next is to be decided with the CAN Edge owners |
| **Which part is damaged** | Not answered | On trial: the node names the suspect bearing part when the diagnosis is switched on ([layer 4](#4-which-bearing-part-is-damaged)) |

**How we got here:**

| Date | Step |
| --- | --- |
| 2026-12-02 | The node computes RMS, peak and kurtosis itself ([concept, stages](firmware/sensorknoten-konzept.md#11-stages)) and gets a first learned baseline with events and raw clips (stage 3). Its trigger sat `k` = 6 spreads above a 24 h median of minute medians ([stage 3 baseline](firmware/sensorknoten-konzept.md#53-baseline-and-trigger)) |
| 2026-12-11 | **Stage A** replaces it: a band learned from single windows, adjustable learning time, saved in flash ([baseline v2](firmware/baseline-v2-design.md#9-stages-and-acceptance)) |
| 2026-12-14 | Python prototype of a fixed health reference with trend detectors ([stage C](research/stage-c-prototype.md)) |
| 2026-12-18 | Impact threshold study: **rule B decided** as the default. Bearing diagnosis study. **Interval mode** agreed as the target application ([changes of that day](research/2026-12-18-changes.md)) |
| 2026-12-19 | Rule B ported to the firmware ([design note](firmware/impact-rule-firmware.md)) |
| 2026-12-21 | Decision: the node evaluates everything locally, the gateway monitors remotely ([detection architecture](firmware/detection-architecture.md#the-decision-of-2026-12-21)) |
| 2026-12-22 | First test of the bearing diagnosis with our own sensor, on a shaker ([results](diagnostics/shaker-results.md)) |
| 2026-12-23 | The bearing diagnosis runs in the background of the firmware, on trial ([bearing core](firmware/bearing-core.md#on-the-node-the-diagnosis-in-the-background)) |

## The detection layers

![A staircase of five cards: 1 features (how strong, how spiky; in firmware), 2 learned band (unusual for this machine; in firmware), 3 rule B (knocking anyway, but worse; in firmware), 4 bearing parts (which part is damaged; on trial), 5 health trend (slowly getting worse; not connected).](assets/fault-detection/detection-ladder.svg)

*Figure 2. Each layer builds on the one below and answers a question that the lower layer cannot.*

### 1. Signal features: how strong, how spiky?

**In the firmware since 2026-12-02.**

![A schematic acceleration signal and the three features computed from it: RMS for the vibration strength, peak for the largest value and kurtosis for impulsiveness. Three features per axis and three axes give nine values per one-second window.](assets/hybrid-merkmale.svg)

*Figure 3. Schematic.*

The sensor measures acceleration on three axes, 26,667 times per second. The node converts the signal to 10,000 samples per second and cuts it into **windows** of one second. For each window and axis it computes three numbers:

- **RMS:** the strength of the vibration over the whole second.
- **Peak:** the largest single deflection. A short knock shows here, even if it hardly moves the RMS.
- **Kurtosis:** how spiky the signal is, whatever its strength. Even noise has about 3, separate short impacts give much more.

Three numbers on three axes make nine values per second. By themselves they catch nothing; they are the raw material for the layers above. Formulas, units, typical causes and a figure to try out are in [event detection, section 1](firmware/ereigniserkennung.md#1-the-nine-channels).

**What they miss:** a second is a coarse summary. A weak bearing fault that rings in one narrow frequency band hardly changes any of the three ([research, question 1](firmware/fehlererkennung-verbessern.md#1-can-a-bearing-fault-hide-from-rms-peak-and-kurtosis)).

### 2. Learned band and events: is this unusual for this machine?

**In the firmware since 2026-12-11 (called stage A).** Accepted on the bench with a still sensor. The knock check failed and the stop check is still open ([acceptance](firmware/baseline-v2-design.md#9-stages-and-acceptance)).

![One channel over 60 windows. A slow load cycle stays inside the normal range between lo and hi and is learned. Two windows above the trigger start an event, which ends after two quiet windows.](assets/band-thresholds.svg)

*Figure 4. One value, its learned range and its limits. Example levels, not a measurement.*

During a **learning time** (1 h by default) the node collects each of the nine values. From them it takes the normal range, `lo` to `hi`, which holds 98 % of the learned values, and a **trigger** line a little above it. The exact rule is in [event detection, section 3](firmware/ereigniserkennung.md#3-the-band-and-its-thresholds).

**What it catches:**

- **Sudden changes.** A value above the trigger starts an event. A value far below the range starts a **drop event**, for example when the machine stops.
- **Short knocks.** The node also checks the peak every 100 ms.
- **The moment before.** An event sends the raw signal from 2 s before the trigger, up to 10 s if set.

**What it misses:**

- **A machine that knocks anyway.** Every knock a little harder than the learned ones starts an event: 14 events in 135 s on the bench ([known limit](firmware/baseline-v2-design.md#known-limit-recurring-impacts-of-varying-strength)). Layer 3 fixes this in simulation and replay.
- **Slow wear.** The band keeps learning, so it follows a fault that grows slowly. Layer 5 is meant to fix this.
- **The cause.** An event does not say what is damaged. That is layer 4.

### 3. Recurring impacts and sustained rise: knocking anyway, but worse?

**In the firmware since 2026-12-19.** Decided on 2026-12-18: **option B is the default**, configurable per preset ([decision](firmware/impact-threshold-study.md#decision-needed)). The preset `machine` uses it with `z` = 4, `trigger impact 2..8` changes the margin and `trigger impact off` returns to stage A ([in the firmware](firmware/impact-rule-firmware.md)). A node updated from an older settings format keeps the rule off until you set it. On the board it was only checked on a quiet bench (30 min armed, 0 events); the impact lines themselves still need a vibration source at the sensor. The rail presets keep stage A until a vehicle recording exists.

![Peak of every window of a synthetic knock-like run over 420 s. In the 5 armed minutes the stage A line sits just above most knocks, and 9 knocks start events. The line of the new rule sits between 7 and 14 m/s² and starts no event.](firmware/figures/impact-threshold/knock-timeline.svg)

*Figure 5. A simulated machine that knocks every 3.1 s. Stage A alone reports every harder knock, rule B does not ([explained](firmware/impact-threshold-explained.md#2-why-recurring-impacts-of-varying-strength-break-it)).*

**What it looks at:** the learned values of each channel, split into two groups. Values far above the usual level (more than 6 spreads above the center) form the **impact cluster**, the knocks. The rest is the **body**, the quiet windows between them. Rule B describes how much the knocks vary and puts the impact trigger **4 standard deviations above the typical knock**. A second test, the **sustained rise**, watches the body: if the level stays above the body trigger for at least 2 windows longer in a row than the longest run seen while learning, an event starts ([how the rule works](firmware/impact-threshold-explained.md#3-how-the-new-rule-works)).

**What it catches:**

- **Real changes on a knocking machine.** The usual knocks no longer cause events: 0.015 false events per hour in simulation, against 40 to 143 per hour for stage A. The simulation judged three channels; a node judges nine, so its rates can be up to three times higher.
- **A level that rises underneath the knocks:** found in 24 of 24 simulated runs.
- **A fault that grows in steps.** It keeps reporting impacts above the learned ones. In a study case, impacts that grew from 1 to 10 m/s² started events from 4.5 m/s² on ([rejected third version](firmware/impact-threshold-explained.md#6-the-rejected-third-version)).
- **On a quiet machine nothing changes.** Without a group of knocks, the rule keeps the stage A lines.

**What it misses:**

- **Small single impacts on a knocking machine.** Once knocks are learned, a single new impact must be 5 to 20 times the typical knock to be noticed, where stage A needs 1.5 to 3 times ([trade-off](firmware/impact-threshold-explained.md#7-the-trade-off-false-events-against-sensitivity)).
- **A rare new group of harder knocks** (1 to 5 % of them) gives 0 to 38 events per hour without end. This is a documented limit: rule B fails visibly rather than silently.

<details>
<summary>The four options of the decision</summary>

| Option | In one line |
| --- | --- |
| A. Stage A as before | Most sensitive, but 61–62 false events per hour on a knocking machine |
| **B. Rule B, `z` = 4 (default)** | 0–0.06 false events per hour; single impacts from 5 to 20 times the typical knock |
| C'. Same rule, `z` = 3 | More sensitive, about one false event per hour |
| D. Settings only (`quantile 99.9`, `k` 10) | No new code, about seven false events per hour |

Numbers with 1 h of learning, from the [decision table](firmware/impact-threshold-explained.md#8-the-decision-options-a-to-d).

</details>

### 4. Which bearing part is damaged?

**On trial.** The firmware computes the diagnosis in the background after `bearing on`. It is off after every start, changes no trigger and no event, and sends its result as a [cycle result](firmware/zyklusergebnis.md) ([bearing core](firmware/bearing-core.md#on-the-node-the-diagnosis-in-the-background)). On the node it was tested only with test pulses and a sensor without a damaged bearing. The method itself ([at a glance](bearing-diagnosis.md)) has been tested on the PC in simulation, on [public recordings of real damaged bearings](research/real-bearing-data.md) and, on 2026-12-22, with our own sensor on a [shaker that replayed such recordings](diagnostics/shaker-results.md). A real use still needs a speed sensor on the node and a measurement on a damaged bearing.

![Three panels with a synthetic outer race fault: the raw acceleration, in which the impacts hide; the envelope of the 2–4 kHz band with one pulse per impact; the envelope order spectrum with lines at 3.6, 7.2 and 10.8.](assets/bearing/envelope-chain.svg)

*Figure 6. Synthetic signal. From the raw vibration to the fingerprint of an outer race fault ([explained step by step](bearing-diagnosis.md#c-envelope-and-order-spectrum-make-the-rate-visible)).*

**What it looks at:** a damaged spot makes the bearing **tick**. Every time a ball rolls over it there is a short impact, and each bearing part has its **own rate per shaft revolution**: on the study's default bearing 3.6 impacts per revolution for the outer race, 5.4 for the inner race, 4.8 for a rolling element and 0.4 for the cage. The node:

1. filters one axis around a structural resonance (2–4 kHz assumed) and takes the **envelope**, the height of the ringing, which rises once per impact,
2. uses a **speed pulse** (one per revolution is enough) to measure the envelope per shaft angle instead of per second, so that a changing speed does not blur the result,
3. looks for lines at each part's rate in this **order spectrum** and names the part whose pattern of lines is present as the **suspect**.

One measurement window lasts 10.65 s. The method is explained step by step in [bearing diagnosis, section 1](bearing-diagnosis.md#1-from-vibration-to-a-damaged-part-in-four-steps).

**What it catches:**

- **In simulation, weak faults that layers 1 to 3 do not see.** Impacts of only **0.02 g** (about 0.2 m/s²) on the outer race, the inner race or a ball were found in every valid window of 10.65 s, with the right part named. A ball fault inside a narrow load zone needs 0.08 g.
- **On public recordings, many race faults.** With the speed known it found 79 of 80 outer race and 74 of 80 inner race faults of the Paderborn data set (CC BY-NC). It missed all 12 outer race faults of the Ottawa set, many ball faults and every cage fault ([real-data results](bearing-diagnosis.md#34-real-damaged-bearings-four-public-data-sets)).

**What it cannot do:**

- **Work without setup.** It needs the speed pulse and the bearing geometry of the measuring point.
- **Say where or how large.** It names a part, not the place on the race, which ball, or the size of the damage.
- **Every bearing type equally well.** If a bearing's rate lies close to a whole multiple of the shaft speed, looseness can look like a bearing fault. Package R cut wrong names on nine simulated geometries from 1,127 to 166 of 5,670 windows and flags the risky types ([other geometries](bearing-diagnosis.md#33-other-bearing-geometries-in-simulation-package-r)).
- **Stay quiet on every healthy bearing yet.** On the public lab data healthy bearings raised suspects (up to 20 of 20 on one data set). An alarm on a rise over a healthy level learned on the machine is the planned fix, to be tried on machine data ([improvements](bearing-diagnosis.md#35-what-the-improvements-change)).
- **Hear very early faults.** The sensor is useful up to about 6 kHz, so faults that ring at 10–30 kHz are out of reach.

A simpler step in the same direction: **frequency band energies**, the vibration energy in a few fixed bands per axis. On a public bearing rig one such band flagged 56 of 56 fault windows where stage A with the time features of layer 1 flagged 6 ([research](firmware/fehlererkennung-verbessern.md#1-can-a-bearing-fault-hide-from-rms-peak-and-kurtosis)). The firmware sends such band values only in a build with `CONFIG_XYZ_SHADOW_BANDS`; they are not used for detection.

### 5. Slow trends against a fixed health reference: slowly getting worse?

**Not connected.** The design calls it stage C ([reference and health](firmware/baseline-v2-design.md#6-reference-and-health)). There is a [Python prototype](research/stage-c-prototype.md) (2026-12-14). A C++ module with a fixed health reference and EWMA and CUSUM detectors, the [health trend](firmware/health-trend.md), is compiled with the firmware and tested on the PC, but live monitoring does not call it.

![Warning delay after drift onset for three drift rates: EWMA against a frozen reference warns after 39 to 89 seconds, while the adaptive band center absorbs 83 to 100 percent of the drift.](research/figures/drift-warning.svg)

*Figure 7. Replay: a rise of +10 to +100 % per hour was added to a short quiet recording. The learning band follows it, a frozen reference does not. On a 24 h recording the warning came later, see below.*

**What it looks at:** the same nine values, but against a **reference that never learns by itself**. It is frozen at the end of the first learning, or when an operator confirms a healthy state, for example after maintenance. Two slow detectors compare every window with it: an **EWMA**, a slowly forgetting average, and a **CUSUM**, which adds up small lasting deviations. Think of a walker on a gentle slope: comparing each step with the previous one, they never notice the climb; comparing with the starting point, they do.

**What it catches:** slow wear that layer 2 learns as normal. In the prototype's replays a step of +30 % gave a notice after 56–60 s, and a linear doubling within 24 h after 2.9–4.8 h. Quiet recordings gave 0 notices in 50 h.

**What it cannot do:**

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

Today layers 1 to 3 judge the machine on the node. With them alone, the fault would be reported in phase 4, and only if it grows fast enough not to be learned. Layer 4 runs only on trial and layer 5 is not connected. That is why these two are the next big steps. The [diagnosis demo](diagnosis-demo.md) plays 24 simulated cycles of exactly this case on a 3D bearing.

## How good is it

There are no results from a real machine yet. Each table says how its numbers were obtained:

- **Bench:** measured with the real node.
- **Replay:** a Python model fed with a recording.
- **Simulation:** synthetic data.
- **Public data:** recordings of damaged bearings from other people's test rigs, not from our sensor.

**Learned band, in the firmware (layer 2)**

| Question | Result | Obtained by |
| --- | --- | --- |
| Does a quiet sensor stay quiet? | **0 events** in 70 min | Bench |
| And for a whole day? | **12 peak events** in 24 h, and 10 events in a second run of 20 h, causes unknown. In the first run device and reference model agreed in all 86,741 windows ([log](research/fault-detection-visualization-brief.md#3-current-limits-and-bench-results)) | Bench |
| What is the smallest impact it finds on a quiet machine? | **0.4 m/s²** | Replay with added impacts ([explained](firmware/impact-threshold-explained.md#56-the-bench-recordings)) |
| Does it stay quiet when someone knocks every 3 s? | **No: 14 events** in 135 s | Bench, 2026-12-16 |
| Does it notice slow growth? | **No.** The band takes in 83 to 100 % of the rise | Replay with an added rise ([research](firmware/fehlererkennung-verbessern.md#2-does-a-slowly-worsening-machine-look-normal)) |
| Do healthy factory machines stay quiet (layer 4)? | **0 of 421** race alarms on three machines, records of 1.3 to 2 s. Damaged races: 7 of 9 reported 4 to 116 days before the bearing change | Public pulp mill data, not our sensor ([factory test](research/factory-bearing-data.md)) |

**Rule B, in the firmware (layer 3)**

| Question | Stage A alone | Rule B | Obtained by |
| --- | --- | --- | --- |
| Events in the knock recording above | 14 | **0** | Replay |
| False events on a machine that knocks | 40 to 143 per hour | **0.015 per hour** (10 in 666 h) | Simulation, 3 of 9 channels ([study](firmware/impact-threshold-study.md#in-short)) |
| Smallest single impact found after knocks of 1 m/s² were learned | 1.5 to 3 m/s² | **5 to 20 m/s²** | Simulation |
| A doubled level underneath the knocks | found | found in 24 of 24 runs | Simulation |

**Bearing diagnosis, on trial (layer 4)**

| Question | Result | Obtained by |
| --- | --- | --- |
| Is a fault of 0.02 g found? | Outer race, inner race and ball in 17 of 17 valid windows each. The cage needs 0.08 g | Simulation ([accuracy](bearing-diagnosis.md#32-bearing-diagnosis-in-simulation-found-wrong-part-healthy)) |
| Is the wrong part named? | Default bearing 0 of 1,064 windows. Eight other geometries 166 of 5,256 | Simulation |
| Are real inner race faults found? | CWRU 2 of 2, Ottawa 12 of 12, Paderborn 74 of 80. **UORED only 1 of 10**: the 10 of 10 reported first came from wrong speeds in its files | Public data, Paderborn is CC BY-NC ([test](research/real-bearing-data.md)) |
| Are real outer race faults found? | CWRU 3 of 3, **Ottawa 0 of 12**, Paderborn 79 of 80, UORED 8 of 10 | The same data |
| Are healthy bearings left alone? | **Not yet.** False calls on CWRU 1 of 1, Ottawa 1 of 12, Paderborn 40 of 80, UORED 20 of 20 | The same data. UORED with the speed read from the signal |
| Do the adopted improvements help? | Paderborn false calls 18 → 0 of 40, all from one 100 Hz line on one bearing. UORED and CWRU unchanged | Held-out public data ([improvements](research/bearing-detection-improvements.md)) |
| Does our sensor pass the signal on unchanged? | Same verdict as the original file for **34 of 36** recordings of real bearings | Bench: shaker with replayed public data ([results](diagnostics/shaker-results.md)) |

**Health reference, not connected (layer 5)**

| Question | Result | Obtained by |
| --- | --- | --- |
| How fast does it report a fast rise (+10 to +100 % per hour)? | 39 to 89 s | Replay, 70 min recording with an added rise |
| How fast does it report a doubling within 24 h? | 2.9 to 4.8 h | Replay, Python prototype |
| Does it stay quiet? | 0 notices in 50 h | Replay of quiet recordings |

**In plain words:** the node learns its machine and reports sudden changes with evidence. The parts that matter most for an early warning, layers 4 and 5, are prototypes. Who is notified of an event is still open. [How sure can we be](bearing-diagnosis.md#38-how-sure-can-we-be) rates each statement about the bearing diagnosis.

**What would confirm it:** about ten years of historical acceleration data, once format and usage rights are settled, a test rig with seeded bearing faults, and a prototype on a machine ([backlog](../TODO.md)).

## Where to read more

| To learn … | Read |
| --- | --- |
| Exactly how the firmware detects events today | [Event detection](firmware/ereigniserkennung.md) |
| How the learned values fit into memory | [The learned set, explained](research/hybrid-lernset.md) |
| Why recurring impacts needed a new rule, and the options | [Impact rule, explained](firmware/impact-threshold-explained.md) and the [study](firmware/impact-threshold-study.md) |
| How a damaged bearing part is named | [Bearing diagnosis at a glance](bearing-diagnosis.md) and [order analysis, explained](firmware/order-analysis-explained.md) |
| Which faults the band can miss and what the research found | [Improving fault detection](firmware/fehlererkennung-verbessern.md) and the [full report](research/detection-improvements.md) |
| How detection fits into measuring in intervals with sleep | [Interval mode and operating modes](firmware/intervallbetrieb-und-betriebsarten.md#3-the-measurement-cycle) |
| How node, gateway and server share the work | [Detection architecture](firmware/detection-architecture.md) |
| All detection figures of 2026-12-18 in one table | [What changed on 2026-12-18](research/2026-12-18-changes.md#10-how-good-is-fault-detection-now) |
| How other products detect faults | [Competitor comparison](competitor-comparison.md) and the [competitor analysis](research/competitor-analysis-sensor-node.md) |
| What it looks like | [Live view](live-view.md) (events on real data) and the [diagnosis demo](diagnosis-demo.md) (bearing results on a 3D model) |

## Glossary

- **Window:** one second of the 10 kHz signal. The node computes its features per window.
- **RMS, peak, kurtosis:** strength, largest deviation and spikiness of the vibration in one window ([layer 1](#1-signal-features-how-strong-how-spiky)).
- **Channel:** one feature on one axis, for example X RMS. The node judges nine.
- **Band:** the learned normal range of a channel, with a trigger line above it ([layer 2](#2-learned-band-and-events-is-this-unusual-for-this-machine)).
- **Spread:** a robust measure of how much the learned values scatter: 1.4826 times the median absolute deviation.
- **Quantile:** the value below which a given share of the learned values lies. `hi` is the 99 % quantile.
- **Event:** the node's report that a channel left its band, with the raw signal around it.
- **Raw clip:** the 10 kHz signal of an event, including the seconds before the trigger.
- **Rule B:** the rule for recurring impacts of varying strength, an impact cluster line 4 standard deviations above the typical knock plus a sustained-rise test ([layer 3](#3-recurring-impacts-and-sustained-rise-knocking-anyway-but-worse)).
- **Envelope:** the height of the ringing after filtering around a resonance. It rises once per bearing impact.
- **Order:** events per shaft revolution. Bearing parts are told apart by their order.
- **Health reference:** a frozen picture of the healthy machine that never learns by itself ([layer 5](#5-slow-trends-against-a-fixed-health-reference-slowly-getting-worse)).
- **EWMA, CUSUM:** two cheap detectors for slow, lasting changes against the reference.
- **Cycle result:** the planned record the node sends after each measurement in interval mode.
- **CAN Edge:** the gateway application on a Raspberry Pi that receives, stores and shows the data.
- **Preset:** a set of detection settings for one mounting position, such as `machine` or `rail-bogie`.
