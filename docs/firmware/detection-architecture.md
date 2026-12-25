# Detection architecture: baselines, triggers and data volume

[Project overview](../../README.md) · [How fault detection works](../fault-detection.md) · [Event detection](ereigniserkennung.md) · [Baseline v2 design](baseline-v2-design.md) · [Deployment profiles](einsatzprofile.md) · [Improving fault detection](fehlererkennung-verbessern.md) · [Concept](sensorknoten-konzept.md#12-open-points)

**Status: decided on 2026-12-21, not yet built.** The node evaluates everything itself (option A, with remote maintenance).

This page explains how the node, the gateway (CAN Edge on the Raspberry Pi) and the server share fault detection, and why. You find the decision first, then the problem behind it, the options and a data budget for continuous monitoring.

## The decision of 2026-12-21

| Part | Job |
| --- | --- |
| **Sensor node** | Measures, learns, evaluates and decides locally. It keeps working when the link is down |
| **CAN Edge and InfluxDB** | Remote monitoring and long-term evaluation: history, trends, dashboards |
| **Return channel, new** | Configuration, approvals and firmware updates over Wi-Fi. LoRa only for small configuration messages |
| **Limits computed by the gateway** (option B) | Not now. Only if rail applications need them later |

**Next step:** find out how much CAN Edge has to change for the return channel, the cycle result, the reference versions and the delivery of updates ([backlog](../../TODO.md)). The [review](../research/detection-architecture-review.md#6-recommended-decision) gives the reasons for the decision.

> [!NOTE] Written for continuous monitoring
> Sections 1 to 4 are the analysis of 2026-12-11. They assume a node that sends all day, for example on a train. The target application since 2026-12-18 is [interval mode](intervallbetrieb-und-betriebsarten.md): the node measures every 10 min to 1 h and produces about 0.1 to 0.6 GB per year ([calculated in the review](../research/detection-architecture-review.md#41-yearly-data-volume)). There, energy and radio time are the limits, not data volume.

**The analysis in short:**

- **The dilemma.** Detection must be sensitive enough to see damage early, quiet enough not to flood the server with raw data on a running train, and configurable for very different mounts (machine, car body, bogie, axlebox). Today one adaptive band per channel does all of this at once, and it cannot.
- **A trigger is a reason to record, not a confirmed fault.** Separating the two is the core idea: the node decides quickly what raw data to keep, and a slower diagnosis decides what is a fault. In this analysis the gateway did that; since 2026-12-21 it is the node's job.
- **Proposed shape (from the draft concept):** four tiers. Continuous compact features, periodic spectra and control clips independent of triggers, fast local events with merged pre/post intervals, and diagnosis against a fixed health reference (drafted for the gateway, decided for the node).
- **Data volume is dominated by raw data.** Monitoring costs about 21 GB per year and sensor at 16 h/day in today's frames. Every raw second costs 60 times a monitoring second, so the raw share, not the trigger count, sets the budget.
- **Still open:** how a trigger storm is limited, and which numbers a real vehicle recording gives ([section 5](#5-open-questions)).

## 1. The dilemma

Four goals pull against each other:

| Goal | What pushes it | What it costs |
| --- | --- | --- |
| **Sensitivity** | Low thresholds, many features, long raw clips | False alarms and data volume |
| **Small data volume** | High thresholds, short clips, few triggers | Missed or late faults, little evidence for diagnosis |
| **Few false alarms** | Wide bands, learned normal events | Lower sensitivity, slow drift is learned as normal |
| **Configurability** | Many settings per mount and preset | More states to test, harder to validate |

Two effects make it worse than the table suggests.

**Drift is absorbed.** The default `continuous` band keeps learning every value inside its end lines. A fault that grows slowly moves the band with it. The research measured that the adaptive center absorbed 83–100 % of an injected slow growth and never alarmed, while a frozen reference with an EWMA warned after 39–89 s. [Research summary](fehlererkennung-verbessern.md#2-does-a-slowly-worsening-machine-look-normal)

**Normal rail events are impulsive.** Rail joints, switches, braking, traction changes and curves produce short, strong impacts that are part of normal running. A band wide enough to ignore them all is blind to a small bearing fault; a band narrow enough to see that fault triggers at every switch. On one real rail pass, a threshold low enough to hit all surveyed track sites also gave about 1234 unmatched alarms per hour. [Track-position replay](../research/detection-improvements.md#measured-track-position-replay)

Operating states make both worse: at standstill, at 40 km/h and at 160 km/h the vibration differs by large factors, and one band over all of them is wide and insensitive. [Operating states](fehlererkennung-verbessern.md#3-what-happens-when-the-machine-changes-its-operating-state)

## 2. What exists today

| Part | State | Where |
| --- | --- | --- |
| Nine channels (RMS, peak, kurtosis per axis, 1 s windows) | Implemented | [Event detection, section 1](ereigniserkennung.md#1-the-nine-channels) |
| Adaptive band per channel (median, MAD, quantiles, `k`, floors) | Stage A, implemented | [Band and thresholds](ereigniserkennung.md#3-the-band-and-its-thresholds) |
| Learning modes `fixed` and `continuous`, learning time 30 s to 7 days, horizon up to 24 h | Implemented | [Learning modes](ereigniserkennung.md#4-learning-modes) |
| 100 ms fast peak path | Implemented | [Events](ereigniserkennung.md#5-events) |
| Event raw data at 10 kHz from a 26 s PSRAM ring (262,144 samples, 1.5 MiB), pre 0–10 s, post in quiet windows, max length | Implemented; consecutive events never resend a sample | [Events](ereigniserkennung.md#5-events) |
| Presets `machine`, `rail-carbody`, `rail-bogie`, `rail-axlebox` | Implemented, rail thresholds not yet from vehicle data | [Presets](einsatzprofile.md#1-presets) |
| Learned band saved in NVS, armed again after restart | Implemented | [Saved settings](einsatzprofile.md#3-saved-settings-and-band) |
| Learned set: hybrid of the newest hour exact plus hourly log-bin histograms, about 485 KiB PSRAM for nine channels instead of 3.3 MiB (both with scratch) | Implemented | [Compact learned set](../research/compact-learned-set.md#recommendation) |
| Adoption of lasting changes and notices | Stage B, planned | [Learning rules](baseline-v2-design.md#5-learning-rules) |
| Fixed health reference and health ratio | Stage C, planned. The module [health trend](health-trend.md) is compiled but not connected | [Reference and health](baseline-v2-design.md#6-reference-and-health) |
| Frequency-band energies in shadow mode | Opt-in build `CONFIG_XYZ_SHADOW_BANDS` sends the band values; learning and judging them exists only as a Python prototype | [Band energies in shadow mode](../research/band-energy-shadow.md) |
| Operating-state context from the gateway, one band per state | Planned, no protocol yet | [Operating states and context](einsatzprofile.md#4-planned-operating-states-and-context) |
| Wi-Fi station and TCP port 5001, live only, no replay | Implemented | [Wi-Fi and TCP](../wifi-tcp.md#select-tcp) |
| Send buffer, replay and gap reporting | Planned | [Transport and loss protection](sensorknoten-konzept.md#7-transport-and-loss-protection), [plan, package D](../superpowers/plans/2026-12-04-sensor-node-latency-and-can-edge.md#d-autonomous-acquisition-wi-fi-and-replay) |
| CAN Edge input for the ESP frames | Work in progress (`m.ziebura/can_edge` PR #3); its decoder knows only the v1 baseline STATUS, not the v2 band group | [Gateway side](sensorknoten-konzept.md#10-gateway-side-can-edge), [plan, package B](../superpowers/plans/2026-12-04-sensor-node-latency-and-can-edge.md#b-first-gateway-slice-from-a-recording) |

In short: the node has one decision path. A crossing of the adaptive band both **keeps raw data** and **means "unusual"**. Nothing records raw data without a trigger, and nothing keeps a reference that does not move.

## 3. The design space

*Options as collected on 2026-12-11. Option A of [section 3.2](#32-where-state-lives) was chosen.*

### 3.1 The tiers

The draft concept proposes four tiers. Each answers a different question and has its own time scale.

```mermaid
flowchart TD
    S["IIS3DWB, 26.7 kHz XYZ"] --> N10["Node: 10 kHz signal, 26 s raw ring"]
    N10 --> T1["Tier 1: continuous features<br/>STATS, band energies, every 1 s"]
    N10 --> T2["Tier 2: periodic spectra and<br/>control clips, trigger independent"]
    N10 --> T3["Tier 3: fast local events<br/>adaptive band, 100 ms path"]
    T3 --> M["Interval planner<br/>merge pre/post ranges, budget"]
    T2 --> M
    M --> Q["Send queue<br/>metadata first, then clips"]
    T1 --> Q
    Q --> G["Gateway (CAN Edge)"]
    C["Vehicle bus or PLC<br/>speed, position, load"] --> G
    G --> T4["Tier 4: diagnosis<br/>fixed health reference, trends,<br/>envelope, order, track position"]
    T4 -.->|"config, state, clip requests"| M
    G --> SV["Server: long-term archive,<br/>fleet comparison, labels"]
```

| Tier | Question it answers | Time scale | Data |
| --- | --- | --- | --- |
| 1 Features | How does the asset vibrate now, and how did it vibrate last month? | Seconds to years | Small, constant |
| 2 Spectra and control clips | What does normal look like in detail, even when nothing triggered? | Minutes | Moderate, constant |
| 3 Events | Did something sudden happen? Keep the raw data around it | Milliseconds to seconds | Variable, can explode |
| 4 Diagnosis | Is this a fault, which one, and is it growing? | Hours to months | Computed, small |

The important property: **tiers 1 and 2 keep diagnostic evidence even when tier 3 never fires.** A bearing fault that grows below every trigger still leaves a trace in the band energies and in the control clips.

### 3.2 Where state lives

| State | Node | Gateway | Server |
| --- | --- | --- | --- |
| Raw ring (seconds) | Yes, must stay on the node | – | – |
| Adaptive trigger band (hours) | Yes, today up to 24 h | Could compute and send versioned limits | – |
| Fixed health reference | Small copy for a local EWMA (stage C) | Owner: versions, approvals, per state | Archive of versions |
| Feature history (days to years) | No room | Days to months | Years, fleet |
| Operating state | Receives it | Derives it from vehicle bus or PLC | – |
| Maintenance labels | – | – | Yes |

**Option A, autonomous node (chosen on 2026-12-21, extended by a return channel):** the node keeps its 24 h band and a local reference; the gateway only stores. Simple and robust when the link drops, but the node cannot know the track, and it knows the operating state only from its own speed and load inputs.

**Option B, gateway-managed node:** the gateway computes limits per operating state from a long history and sends them to the node with a version and a time to live. The node keeps a short local fallback band for the time without gateway. More accurate, but needs a **configuration protocol from the gateway to the node**, which the read-only GSV-32 convention does not have today. [Open points of the design](baseline-v2-design.md#11-open-points)

### 3.3 Trigger means "record", not "fault"

> [!NOTE] Since the decision of 2026-12-21
> The separation stays, but the node makes the diagnosis itself. Sections 3.3 to 3.5 give the reasoning of 2026-12-11, in which the gateway did it. Gateway limits come back only if rail needs them.

Separate three outcomes, because they need different reactions:

| Outcome | Example on a train | Reaction |
| --- | --- | --- |
| **Acute anomaly** | A sudden impact far above anything learned | Event with raw data, immediately |
| **Normal recurring event** | A switch at the same position on every pass | Count it, maybe a short clip, no alarm |
| **Long-term suspicion** | Band energy rising for a week | Gateway raises the recording density, a person looks |

Only the gateway, with speed, position and history, can tell the second from the first. The node should therefore treat its trigger as a **recording reason** and the gateway should decide what is a fault.

### 3.4 Fixed health reference and adaptive trigger baseline

The two baselines have different jobs ([design, section 2](baseline-v2-design.md#2-concept-two-baselines-with-different-jobs)):

- The **adaptive band** follows normal change so that it does not trigger forever. It must absorb drift; that is its job.
- The **fixed health reference** never learns on its own. It is taken from an approved healthy state, per operating state, and only replaced on purpose (after maintenance). A slow drift shows as a rising health ratio or an EWMA or CUSUM statistic against it.

This was open on 2026-12-11: node (fast, works offline), gateway (has states and history), or both. **Decided on 2026-12-21:** on the node, with approval over the return channel ([section 5](#5-open-questions)).

### 3.5 Operating-state context

One band per operating state (standstill, slow, medium, fast; or idle and load on a machine) is the clean fix for state changes. The research found 0 of 4 small faults with one band for two states and 4 of 4 with one reference per state, with the remaining false alarms at the transitions. The node cannot know the state from vibration alone, so the gateway must send it, with a time, a validity and a fallback "unknown". [Operating states](einsatzprofile.md#4-planned-operating-states-and-context)

### 3.6 Interval merging

Several triggers close together must not send the same samples twice. Each trigger at sample `t` requests the half-open range `[t − pre, t + post)` in 10 kHz sample indices. Overlapping or touching ranges merge into one.

Example from the draft concept: triggers at 12, 15 and 24 s with pre = post = 10 s request [2, 22), [5, 25) and [14, 34). Merged, that is [2, 34): 32 s instead of 60 s, 1.92 MB instead of 3.60 MB of 10 kHz XYZ int16 payload.

The firmware already never resends a sample across consecutive events ([events](ereigniserkennung.md#5-events)). Long events already stream while they run. If the link is too slow, overwritten samples show as a gap in the sample index. What is missing: control clips through the same planner and explicit gap records.

### 3.7 Periodic control clips

A short raw clip at a fixed interval, independent of any trigger, for example 4 s every 10 min. It shows the gateway what normal looks like in each operating state and catches what no trigger sees. Vary the moment within the interval, so the clips do not always land at the same place on the line, and favour states that are rarely recorded.

### 3.8 Rate limits and trigger storms

A train that triggers at every joint would fill the link. Options, none implemented:

- A **token bucket** per node: raw seconds per hour as a budget, refilled at a fixed rate. When empty, events still send their metadata (time, channel, value) but no or shorter raw data.
- **Priorities** in the send queue: event metadata first, then event clips, then control clips, then spectra ([research](../research/detection-improvements.md#node-and-can-edge)).
- **Visible saturation:** count suppressed clips and report them, so the gateway knows that the budget was the limit. Never lose data silently.
- **Do not raise safety thresholds** automatically to make a storm go away. A permanently high raw share means the strategy or the budget is wrong for that mount.

### 3.9 Offline queue

Today the 26 s ring is an acquisition buffer, not a queue, and TCP has no replay ([Wi-Fi page](../wifi-tcp.md#select-tcp)). A field node needs a bounded queue that keeps event metadata before clips, stable device, session and event IDs for deduplication on the gateway, and explicit gap records. PSRAM limits it: 5,074 KiB were free on 2026-12-16. [Plan, package D](../superpowers/plans/2026-12-04-sensor-node-latency-and-can-edge.md#d-autonomous-acquisition-wi-fi-and-replay)

## 4. Data budget

### 4.1 Rates

Recomputed from the [frame format](../usb-schnittstellen.md#41-raw-mode-frame-format-v1): every frame has 7 bytes of envelope and a 24-byte common header, 31 bytes in all.

| Data | Bytes per second | Derivation |
| --- | ---: | --- |
| Monitoring stream, no events | 1,013 | STATS 84 + 31, band header 48 + 31, nine band channels 9 × (60 + 31) |
| STATS frame only | 115 | 84 + 31 |
| Event raw data in RAW frames, 10 kHz XYZ | 60,700 | 20 frames × (4 + 500 × 6 + 31) |
| 10 kHz XYZ payload only | 60,000 | 10,000 × 3 axes × 2 bytes |
| Compact feature archive (example) | 100 | 18 float32 values plus 28 bytes context, an assumption of the draft |
| One full spectrum set, nine frames | 25,065 bytes | 3 axes × 2049 bins, three frames per axis |

The budget holds on both links. On 2026-12-13 a 60 s monitoring capture without events measured 1,014 B/s over USB and 1,020 B/s over TCP, with the same frame types: INFO once, STATS 115 B/s and the band group about 900 B/s. The 14.1 KiB/s that the [Wi-Fi page](../wifi-tcp.md#memory) reported for 2026-12-11 contained about 790 KiB of extra data, which in the monitoring profile can only be event raw data (about 13 s) or a stretch in the full profile; that recording was not kept. [Measurement and explanation](../wifi-tcp.md#monitoring-rate-over-usb-and-tcp)

### 4.2 Formulas

- Active time per year: `T = operating days × hours per day × 3600`.
- With a trigger log: `U` = total length of the union of all trigger and clip intervals. Then `D = T × monitoring rate + U × raw rate`, and the raw share is `p = U / T`. This is exact.
- Without a log, assuming independent random triggers (Poisson) at `r` per hour with window `w = pre + post` seconds: `p = 1 − exp(−r × w / 3600)`.
- Periodic clips of length `c` every `I` seconds: `d = min(1, c / I)`. Combined, if independent: `p_total = p + (1 − p) × d`.

Real triggers cluster, and a persistent disturbance stretches an event, so the Poisson model is only a planning aid. A **measured raw share** is the number to plan with.

### 4.3 One sensor for a year

Assumptions: 16 operating hours per day, 365 days, no control clips, decimal GB, uncompressed, no file system or database overhead. "Today" = monitoring frames plus RAW frames; "compact" = 100 B/s archive plus raw payload.

| Triggers per hour | Raw share, 2 + 2 s | Today, GB | Compact, GB | Raw share, 10 + 10 s | Today, GB | Compact, GB |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 0 % | 21.3 | 2.1 | 0 % | 21.3 | 2.1 |
| 1 | 0.11 % | 22.7 | 3.5 | 0.55 % | 28.4 | 9.1 |
| 6 | 0.66 % | 29.8 | 10.5 | 3.28 % | 63.1 | 43.5 |
| 30 | 3.28 % | 63.1 | 43.5 | 15.4 % | 217 | 196 |
| 120 | 12.5 % | 181 | 160 | 48.7 % | 642 | 616 |

- **Take the 2 + 2 s columns as a lower limit.** The table uses clips of 4 s. With these settings the firmware's clips last about 5 s at least, because the second that triggered counts too ([events](ereigniserkennung.md#5-events)).
- **Control clips** of 4 s every 10 min add `d` = 0.67 %. With 6 triggers per hour at 2 + 2 s that gives 38.2 GB today or 18.8 GB compact.
- **A continuous 10 kHz raw stream** would be 1.26 TB per year at 16 h/day and 1.89 TB at 24 h/day.
- **One spectrum set per minute** adds 8.8 GB per year at 16 h/day.
- **Reading the table:** a train that triggers twice a minute with 10 + 10 s windows reaches hundreds of GB per sensor and year. That is the case to prevent. The compact archive only helps on disk; on the link the node still sends 1,013 B/s until a compact monitoring protocol exists.

The calculation is reproducible: the [brief](../research/detection-architecture-brief.md) asks for a calculator script.

## 5. Open questions

The decision of 2026-12-21 answers some of the questions of 2026-12-11. The numbers stay, because other pages refer to them.

| Question | State on 2026-12-22 |
| --- | --- |
| 1 History | **Decided:** long history in CAN Edge and InfluxDB |
| 2 Ownership of limits | **Decided:** the node (option A) |
| 3 Gateway to node protocol | **Decided that it comes**, over Wi-Fi. The protocol is open |
| 4 Operating states | For machines from the node's own speed and load inputs (planned). Open for rail |
| 7 Health reference | On the node, with approval over the return channel. The statistic is open |
| 12 Rate of 14.1 KiB/s | Closed on 2026-12-13 |
| 5, 6, 8 to 11 | Open |

1. **History:** does the long feature history live only on the gateway, with the node keeping 24 h (hybrid set), or does the node also keep longer summaries?
2. **Ownership of limits:** autonomous node (option A) or gateway-managed limits with a version and time to live (option B)? What does the node do when the limits expire?
3. **Gateway to node protocol:** configuration, operating state and clip requests need a path from the gateway to the node. This conflicts with the read-only GSV-32 convention and needs the CAN Edge maintainer.
4. **Operating states:** which signals (speed, traction, braking, door state, position) are available on the vehicle bus, with which delay and quality?
5. **Classification of normal rail events:** on the node (simple rules) or only on the gateway (position, recurrence across passes)?
6. **Budget:** how many raw seconds per sensor and day are acceptable, and who sets it? What happens when the budget is spent?
7. **Health reference:** where it lives, how it is approved, and which statistic (ratio, EWMA, CUSUM) raises a notice.
8. **Band energies:** which bands per mount, and when do they leave shadow mode? The [prototype](../research/band-energy-shadow.md#recommendation) proposes edges and conditions; both need field recordings.
9. **Compact monitoring protocol:** send STATS and bands only on change plus a periodic checkpoint, to cut the 1,013 B/s on the link?
10. **Retention:** how long are seconds, minutes, spectra, control clips and event clips kept on the gateway and the server?
11. **Validation:** which recordings from a car body and a bogie settle k, floors and states? The rail presets are starting points only ([open points](einsatzprofile.md#5-open-points)).
12. **The 14.1 KiB/s** monitoring rate over TCP: closed on 2026-12-13. Without events, monitoring sends 1,020 B/s over TCP and 1,014 B/s over USB; the 14.1 KiB/s run contained event raw data or a full-rate stretch ([section 4.1](#41-rates)).

This architecture is for condition monitoring and diagnosis. It is not a safety function; vehicle approval and independent protection functions are separate.

## 6. References

**In this repository:**

- [Event detection](ereigniserkennung.md): what the node does today
- [Baseline v2 design](baseline-v2-design.md): [learning modes](baseline-v2-design.md#3-learning-modes-and-the-learning-time), [learning rules](baseline-v2-design.md#5-learning-rules), [reference and health](baseline-v2-design.md#6-reference-and-health), [open points](baseline-v2-design.md#11-open-points)
- [Deployment profiles](einsatzprofile.md): presets, sensor limits per mount, planned operating states
- [Improving fault detection](fehlererkennung-verbessern.md) and the full [research report](../research/detection-improvements.md)
- [Compact learned set](../research/compact-learned-set.md): the hybrid learned set
- [Smart sensor node concept](sensorknoten-konzept.md): tiers, transport, gateway side
- [Optimisation catalogue](optimierungen.md): memory and CPU
- [Wi-Fi station and TCP data](../wifi-tcp.md) and the [frame format](../usb-schnittstellen.md#41-raw-mode-frame-format-v1)
- [Sensor node latency and CAN Edge plan](../superpowers/plans/2026-12-04-sensor-node-latency-and-can-edge.md)
- [Project TODO](../../TODO.md)
- Sensor background where needed: [IIS3DWB datasheet](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf) (range and noise), [AN5444](../referenz/pdf/ST_AN5444_IIS3DWB.pdf) (FIFO and timing)

**Outside the repository:**

- The draft concept "Langzeitmonitoring und intelligente Rohdatenaufzeichnung" (German, 2026-12-11). It is the source of the four tiers, the interval-merge example, the Poisson formula and the budget table above. Its numbers were rechecked against the frame format for this page. It is not in the repository; ask the project owner for a copy.
- CAN Edge pull request `m.ziebura/can_edge#3` on the project's Forgejo server: the ESP input for the gateway, work in progress.
