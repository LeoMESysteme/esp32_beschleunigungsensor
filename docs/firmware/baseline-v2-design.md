# Baseline v2: adjustable learning, adaptive band and health reference

[Project overview](../../README.md) · [Event detection](ereigniserkennung.md) · [USB interfaces, baseline STATUS](../usb-schnittstellen.md#baseline-status) · [Live view](../live-view.md) · [Concept](sensorknoten-konzept.md)

**Status, 2026-12-25: stage A is in the firmware, with rule B for recurring impacts. Stages B and C are planned.** Proposal of 2026-12-09, stage A implemented on 2026-12-11.

This is the specification of the learned band: definitions, learning rules, frame layouts and acceptance criteria. It is written for whoever changes the firmware, the live view ([xyz-live.html](../../tools/xyz-live.html)) or the reference model ([events.py](../../scripts/events.py)). To learn how the detection works today, read [event detection](ereigniserkennung.md) instead.

| Part of this specification | State |
| --- | --- |
| Window values, band and thresholds ([section 4](#4-definitions)), both modes, adjustable learning time and horizon ([section 3](#3-learning-modes-and-the-learning-time)) | **In the firmware** |
| Band group after every window ([section 8.1](#81-frames-per-window)), `K` and `RESET` from the data port ([section 8.4](#84-settings-from-the-viewer)) | **In the firmware** |
| `LEARN`, `MODE` and `HORIZON` from the data port ([section 8.4](#84-settings-from-the-viewer)) | Done since `0203e07`. Older firmware drops lines longer than 8 characters |
| Saved band and settings in NVS | **In the firmware**, ahead of stage C ([details](einsatzprofile.md#3-saved-settings-and-band)) |
| Hybrid learned set instead of the full float32 ring | **In the firmware** ([explained](../research/hybrid-lernset.md)) |
| Pending buffer and adoption of a new level ([section 5](#5-learning-rules), rules 3 to 5) | Planned, stage B |
| Notice frames ([section 8.1](#81-frames-per-window)), `trigger adopt` | Planned, stage B |
| Reference, health ratio and levels ([section 6](#6-reference-and-health)), `baseline accept`, `health` | Planned, stage C. There is a [Python prototype](../research/stage-c-prototype.md), and the C++ module [health trend](health-trend.md) is compiled but not connected |
| Rule for recurring impacts ([known limit](#known-limit-recurring-impacts-of-varying-strength)) | **In the firmware**: [rule B](impact-rule-firmware.md), chosen on 2026-12-18, on in the preset `machine`. Not yet checked with real impacts on the board |

**Acceptance:** passed on the bench with a still sensor. The knock check of 2026-12-16 failed, and the stop check is still open ([section 9](#9-stages-and-acceptance)).

## 1. Why

This section describes the baseline **before** v2, called stage 3 ([concept 5.3](sensorknoten-konzept.md#53-baseline-and-trigger)). It worked on the bench, but the detection demo in the live view showed these problems:

| # | Problem | Cause in stage 3 |
| --- | --- | --- |
| P1 | The band is too tight. Normal windows touch the end lines and false events are frequent | The spread is the MAD of the **minute medians**. A median of 60 windows scatters far less than single windows, so `k × sigma` covers much less than it seems |
| P2 | A slow recurring pattern, such as a knock every 3 s, triggers on every occurrence and is never learned | The median ignores the minority of windows that contain the knock, and windows of an event are not learned |
| P3 | A lasting change of level, for example a new load, gives endless events, and the band stops adapting | Event windows are not learned. The event ends at `max_s`, and the next window triggers again |
| P4 | Simply learning everything would let a slowly failing bearing become the new normal | There is only one baseline, and it is meant to adapt |
| P5 | Learning takes at least 2 min and is always built from 60-window minutes | Fixed two-stage median (minute median, then a ring of 1440 minutes) |
| P6 | Every formula change breaks the viewer | The viewer recomputes the thresholds from median, MAD, `k` and the floors |
| P7 | The lower half of the band hardly follows the data | The drop thresholds are capped at ½ and ¾ of the median. On a narrow band the cap always wins, so the drop lines sit at fixed fractions of the median |
| P8 | The band looks loose: the trigger sits far above the normal swing | `k = 6` times a spread that is measured on minute medians. Lowering `k` alone makes the crests of a normal swing trigger, because that spread underestimates how far single windows scatter |

### What "dynamic" means here

The band is **not** a curve that follows the signal. It describes the level and spread of the normal values over a memory horizon and is re-estimated as new windows come in. A slow cyclic change, for example a load cycle, must lie **inside** the band, between its lower and upper edge. A band that traced the curve would also trace a fault and never trigger. Machines whose normal behaviour depends on the operating state (idle, running, different products) need one band per state. That is an open point (section 11), not part of v2.

### Phase reference in the simulator

<details>
<summary>Simulator only: a load-cycle model that is not planned for the firmware in this form</summary>

This model must not go into the firmware: as soon as period or level wander a little, its frozen phase and level no longer fit the machine. A model that follows the phase was [tested on the PC](../research/load-cycle-model.md) on 2026-12-27 and failed on the recording of a real compressor.

The simulator can detect a change in timing even when the signal still has its usual amplitude. It estimates the load period from the 1 s RMS windows, searching for periods of at least 12 s with at least two observed cycles. It fits an offset and a sine to each channel with a clear cycle after trimming extreme learning samples and refitting without large residuals. The expected range at each time comes from the fitted sine and the 98th percentile of the absolute, median-centered residuals. The usual symmetric `k` margin applies outside that range. A channel with insufficient evidence of a cycle uses a fixed normal range. After arming, the reference and learned spread are frozen and the band moves with the predicted phase, including during an event. **Phase shift** advances the simulated load by one quarter of a cycle to test this detector.

</details>

## 2. Concept: two baselines with different jobs

| | Adaptive band | Reference |
| --- | --- | --- |
| Question | Did something change **suddenly**? | Is the machine still as **healthy** as when it was accepted? |
| Learns | Continuously over a memory horizon (continuous mode) or once (fixed mode) | Once, at the end of the first learning, or when an operator runs `baseline accept` |
| Adapts to lasting changes | Yes, by a visible adoption rule (section 5) | Never by itself |
| Output | EVENT frames with raw data, as today | Health ratio per channel, health notices |

A failing bearing can become normal for the adaptive band, but it keeps rising against the reference. Nothing goes silent, because every adoption is reported and the reference never moves on its own.

## 3. Learning modes and the learning time

- **`fixed`**: learn for the learning time, then freeze the band. The band is also the reference. Suitable for short bench tests and for machines with a single, steady state.
- **`continuous`** (default): learn for the learning time before arming, then keep learning without end over the horizon. Lasting changes are adopted by the rule in section 5. The reference is captured when learning first completes.

The learning time is adjustable: `30s`, `1m`, `2m`, `10m`, `1h` or any value between 30 s and 7 days. The device may arm only after the learning time **and** at least 30 learned windows. The 2-minute minimum goes away.

The horizon (continuous mode) is the memory of the band: 1 min to 24 h, default 1 h. Windows older than the horizon drop out of the statistics.

## 4. Definitions

All three implementations (firmware, `events.py`, viewer text) must use these definitions. Only the firmware computes them; the viewer receives the results (section 8).

**Window values.** `v[c]` is the value of channel `c` (X, Y, Z × RMS, peak, kurtosis) of one 1 s window, as in STATS today.

**Learned set.** For each channel, the window values that the learning rules (section 5) accepted within the horizon. In fixed mode the horizon is the learning time.

**Band statistics over the learned set**, per channel:

| Symbol | Definition |
| --- | --- |
| `center` | Median |
| `spread` | `1.4826 × MAD` of the window values (not of minute medians). This fixes P1 |
| `hi` | Quantile `q` (default 0.99) |
| `lo` | Quantile `1 − q` (default 0.01) |

Quantiles use the numpy `linear` definition. The firmware may compute them from a histogram instead of sorting. The histogram uses documented bins with a target of 0.5 % relative quantisation error at full precision. `events.py` uses the same bins. The [hybrid learned set](../research/compact-learned-set.md#recommendation) keeps up to 3,600 recent values exactly and uses hourly log-bin summaries for longer horizons. An hour with more than 320 occupied bins is coarsened to fit, which can increase its quantisation error beyond 0.5 %. Bins below the smallest normal float32 (bit pattern below `0x00800000`) expand to exactly 0 in the firmware and in `learned_set.py`, so the result does not depend on the subnormal handling of the FPU. The exact ring has 600 extra slots per channel (`snapshot_margin`, 10 min): the low-priority band task copies channel by channel, and a copy delayed beyond that margin is discarded and retried. Recomputing every 10 windows is enough. Measure the load of the `band` task (target below 1 % of core 0, where it runs).

*History:* the first version of stage A kept float32 values (3.3 MiB including scratch) and selected the quantiles exactly. The hybrid needs about 488 KiB including scratch. Its computing time on the board has not been measured ([optimisation catalogue](optimierungen.md#learned-set-as-fp16)).

**Thresholds:**

```text
trigger    = max(hi + k × spread, floor)
end        = max(hi + k/2 × spread, 0.8 × floor)
drop       = lo − k × spread                         if drops are on and center ≥ floor > 0
drop end   = lo − k/2 × spread                       else −infinity for both
```

The band is symmetric: the lower half follows the learned data exactly like the upper half (P7). The fixed ½ and ¾ caps of v1 go away. They were a guard against triggering on small dips of a too-narrow band, and the window spread now provides that.

**Band width (P8).** With `hi` and `lo` the band starts at the edges of the normal swing, not at its middle. `k` only adds a margin outside them. With the default `k = 3` and a curve that swings ±8 %, the trigger sits about 3 spreads above the highest normal windows, close to the curve but above its crests. In v1 the trigger was `k = 6` spreads above the middle. The [live view simulator](../live-view.md#try-a-trigger-without-hardware) shows the learned normal range and offers **Margin k** presets of 0.5, 1, 3 and 6.

`k` is now a margin beyond the normal range, not a distance from the median. The default becomes **3**. The quantiles already contain recurring patterns that occur in at least `1 − q` of the windows. A knock every 3 s sits in about a third of the windows, so `hi` lies among the learned knocks. This fixes P2 only for patterns that repeat with nearly the same strength; hand knocks still trigger ([known limit](#known-limit-recurring-impacts-of-varying-strength)). A pattern rarer than 1 % of the windows still triggers. For precise checks of regular impacts, the impact rhythm mode stays.

**Phase:** `off` (triggers off), `learning`, `armed`, `event`, plus a new flag `holding` (section 5) that the viewer shows.

**Example** with the numbers of the live view demo (X RMS, `center` 0.326, `spread` 0.018, `lo` 0.29, `hi` 0.36, `k` 3, floor 0.1): trigger 0.414, end 0.387, drop end 0.263, drop 0.236. All four lines move when `lo`, `hi` or the spread move.

## 5. Learning rules

**In the firmware: rules 1, 2 and 6.** Values outside the end lines are left out and not kept. Rules 3 to 5 are stage B, rule 7 is stage C. Until then a lasting new level gives one event after another.

1. **Learning phase:** every finite window is learned. Nothing triggers.
2. **Armed, continuous mode:** a channel learns its value when that value lies inside its own end lines. Each channel is judged alone. Fixed mode learns nothing while armed.
3. **Window outside the end lines** (in or near an event): goes into a **pending** buffer per channel instead of the learned set. In fixed mode the pending buffer is not used.
4. **Adoption** (continuous mode only). This is a majority rule with a time scale:
   - If more than `share` (default 50 %) of the windows of the last `adopt window` (default 10 min) were outside the end lines of the same channel in the same direction, **or** if `adopt count` (default 3) events in a row on that channel reached `max_s`,
   - then the pending windows of that channel are learned. The band moves to the new level. The device sends an **adopted** notice with the old and new center.
5. Short, isolated events never reach the adoption rule. Their pending windows expire after the `adopt window` without being learned, as today.
6. During an event the band is **held**: thresholds stay as they were when the event started. The viewer shows this as "holding", with the reason.
7. **The reference never learns.** Adoption changes only the adaptive band.

The adoption rule is what lets the band follow P3 instead of producing endless events. The notice and the reference prevent P4.

## 6. Reference and health

**Planned, stage C.** Until then the health field of the channel frame is 255 (no reference), and reference center and ratio are NaN.

- **Capture:** at the end of the first learning, and with `baseline accept` (operator confirms a good state, for example after maintenance). The reference stores `center`, `spread`, `lo` and `hi` per channel and the time it was taken.
- **Persistence:** reference and adaptive band go to NVS. Write the reference when it changes, and the adaptive band at most every 10 minutes (flash wear). *Implemented for the adaptive band on 2026-12-11* ([saved settings](einsatzprofile.md#3-saved-settings-and-band)); the reference follows with stage C.
- **Health ratio:** `ratio = center / reference center` per channel, sent every window.
- **Health levels:** per feature, a warn and an alarm ratio. Defaults: RMS 2.0 and 4.0 (+6 dB and +12 dB), peak 2.0 and 4.0, kurtosis 1.5 and 2.5. A level change (ok → warn → alarm and back) is sent as a health notice. The ratio has a hysteresis of 10 %, so the level does not chatter. In a pulp mill an RMS ratio of 2.0 showed [4 of 10 damaged bearings and 1.3 showed 8](../research/level-reference.md#what-follows), but 1.3 also came for 7 of 32 bearings labelled healthy, and two test rigs did not confirm it. For peak and kurtosis see the [test of the planned limits](../research/health-limits.md): peak does about as well as the RMS, and kurtosis adds nothing beside the two.
- **Trends over days and weeks** belong on the gateway and in Grafana, where there is storage. The device only supplies the ratio and the notices.

## 7. Settings and shell commands

The rows with `adopt`, `baseline accept`, `baseline reset all` and `health` are planned. The commands that exist are listed in [USB interfaces](../usb-schnittstellen.md#shell-commands).

| Command | Meaning | Default |
| --- | --- | --- |
| `trigger mode fixed\|continuous` | Learning mode, section 3 | `continuous` |
| `trigger learn <duration>` | Learning time before arming, 30 s to 7 d. Accepts `s`, `m`, `h`, `d` suffixes, a plain number is seconds | `1h` |
| `trigger horizon <duration>` | Memory of the continuous band, 1 min to 24 h | `1h` |
| `trigger k <x>` | Margin beyond the normal range in spreads, 0.5 to 20 | 3 |
| `trigger quantile <p>` | Upper quantile in percent, 90 to 99.9. The lower one is `100 − p` | 99 |
| `trigger adopt <n>\|off` | Max-length events in a row that adopt a new level, 1 to 20 | 3 |
| `trigger adopt share <percent> <duration>` | Share of outside windows and the window for adoption | 50 %, 10 min |
| `trigger drop on\|off`, `floor`, `pre`, `post`, `max`, `rhythm`, `accept` | Unchanged | |
| `baseline accept` | Capture the reference now | |
| `baseline reset` | Forget the adaptive band and start learning. Keeps the reference | |
| `baseline reset all` | Forget band and reference | |
| `health <rms\|peak\|kurt> <warn> <alarm>` | Health ratios | see section 6 |

The same settings can also be changed from the data port (section 8.4), so the live view can offer them for a real sensor as it does for the simulator.

`events` and `baseline` print the new fields. Today these are mode, learning progress, set fill and holding. Pending windows and adoptions come with stage B, reference age, ratios and health levels with stage C. Note in the changelog that `k` changed its meaning.

## 8. Data for the live view

The live view must show real sensor data the same way it shows the simulator: the values, the band that judged each window, the state, the events and the notices. The simulator in the page will produce exactly these frames, so the demo and the device stay identical.

The viewer only reads the data port, apart from the settings commands in section 8.4. It must draw exactly what the device decided, so these rules apply:

1. **The device sends every number the viewer draws.** The viewer never recomputes thresholds. This fixes P6 and allows later formula changes.
2. **The frames of window *i* carry the thresholds that judged window *i*** (v1 sent the thresholds for the next window). The viewer draws them over window *i* without shifting.
3. **The frames stay readable by the current tools.** `capture_xyz.py` and the viewer of today skip a non-final STATUS frame with a body of 41 to 104 bytes. Every new frame below fits. EVENT frames keep their kinds 1 and 2, because older `capture_xyz.py` versions reject other kinds.

### 8.1 Frames per window

After the STATS frame and the EVENT frames of a window, the device sends one group of **ten non-final STATUS frames**: one header and nine channel frames, all with the window's first 10 kHz sample as the frame index and the window's completion time as the timestamp. The group replaces the v1 baseline STATUS (flags 2). If the PC falls behind, skip whole groups, never single frames of a group. Health and adoption notices follow as separate STATUS frames when they occur.

All fields are big-endian, as everywhere in the protocol. Bodies shorter than 41 bytes are padded with zeros to 41 bytes.

**Band header STATUS** (flags byte = 4), 48 bytes:

| Offset | Size | Field |
| --- | --- | --- |
| 0 | 1 | Flags `4` |
| 1 | 1 | Phase: 0 off, 1 learning, 2 armed, 3 event |
| 2 | 1 | State bits: 0 holding, 1 fixed mode, 2 reference valid, 3 drops on, 4 rhythm mode, 5 band restored after a restart, 6 hybrid learned set (clear on older exact-set recordings), 7 [impact rule B](impact-rule-firmware.md) on |
| 3 | 1 | Version of this layout, `1` |
| 4 | 4 | Learned windows since reset (`u32`) |
| 8 | 4 | Learning time in windows (`u32`) |
| 12 | 4 | Horizon in windows (`u32`, fixed mode: = learning time) |
| 16 | 4 | Values in the smallest learned set of the band in use (`u32`), 0 before the first band. Shows how full the horizon is, up to about 12 windows late |
| 20 | 4 | `k` (`f32`) |
| 24 | 4 | Upper quantile `q` (`f32`, 0.99) |
| 28 | 12 | Floors RMS, peak, kurtosis (`f32` each) |
| 40 | 4 | Adoptions since reset (`u32`) |
| 44 | 4 | Age of the reference in s (`u32`, 0 when none) |

**Channel STATUS** (flags byte = 8), 60 bytes, nine per window:

| Offset | Size | Field |
| --- | --- | --- |
| 0 | 1 | Flags `8` |
| 1 | 1 | Channel 0 to 8 (X RMS, X peak, X kurtosis, Y RMS, …) |
| 2 | 1 | Verdict bits for this window: 0 above trigger, 1 below drop, 2 outside the end lines, 3 learned, 4 pending, 5 ignored (not finite) |
| 3 | 1 | Health: 0 ok, 1 warn, 2 alarm, 255 no reference |
| 4 | 4 | Trigger (`f32`) |
| 8 | 4 | End (`f32`) |
| 12 | 4 | Drop end (`f32`, −infinity when none) |
| 16 | 4 | Drop trigger (`f32`, −infinity when none) |
| 20 | 4 | Center (`f32`) |
| 24 | 4 | Spread (`f32`) |
| 28 | 4 | `lo` (`f32`) |
| 32 | 4 | `hi` (`f32`) |
| 36 | 4 | Reference center (`f32`, NaN when none) |
| 40 | 4 | Health ratio (`f32`, NaN when none) |
| 44 | 4 | Pending windows (`u32`) |
| 48 | 12 | Zero while rule B is off. With rule B: body trigger and body end (`f32` each), cluster size (`u16`), run and longest learned run (`u8` each), see [impact rule B](impact-rule-firmware.md#3-shell-setup-protocol-and-data-port) |

The window value itself stays in STATS.

**Notice STATUS** (flags byte = 16), 44 bytes, only when something happens:

| Offset | Size | Field |
| --- | --- | --- |
| 0 | 1 | Flags `16` |
| 1 | 1 | Reason: 1 adopted a new level, 2 health level changed, 3 reference captured, 4 baseline reset, 5 settings changed |
| 2 | 1 | Channel (255 = all) |
| 3 | 1 | New health level (reason 2), else 0 |
| 4 | 4 | Notice ID (`u32`, counts up from boot) |
| 8 | 4 | Old value (`f32`: old center, old ratio) |
| 12 | 4 | New value (`f32`) |
| 16 | 8 | First 10 kHz sample of the window it refers to (`u64`) |
| 24 | 20 | Reserved, zero |

**EVENT frames** stay as they are. Median and MAD carry `center` and `spread / 1.4826`. Threshold carries the threshold that started or ended the event. A drop event keeps flag 64.

### 8.2 Order and alignment

For window *i* the data port sends, in this order:

1. **STATS** of window *i* (frame index = first 10 kHz sample of the window).
2. **EVENT** start or end frames that window *i* caused.
3. **Band group** of window *i*: header, then channels 0 to 8, all with the **same frame index as the STATS frame**.
4. **Notices** caused by window *i*, with the same frame index.

Further rules:

- **Matching:** the viewer matches a band group to its STATS frame by the frame index, not by arrival time. A group without a STATS frame, or a STATS frame without a group, is drawn as a gap. The viewer never interpolates a band and never reuses the previous one.
- **Joining mid-session:** a viewer can connect at any time. Every header carries all settings and the learning state, so the first complete group is enough to draw. There is no history: the plot starts at the first group.
- **Special values:** −infinity means "this channel cannot drop" (no line). NaN means "no reference" (no health). Values are in m/s² for RMS and peak; kurtosis has no unit.
- **Event spans:** an event spans from the START frame index to the END frame index. The END raw end is where its raw data stops.
- **Session stop:** the final STATUS (flags 1) ends the session as today. Band groups stop with it.

### 8.3 What the viewer draws, field by field

| Drawn element | Source |
| --- | --- |
| Dot of a window | STATS value of the channel at the window's index |
| Red ring | Channel verdict bit 0 or 1 |
| Hollow dot (pending) / filled dot (learned) | Channel verdict bits 4 and 3 |
| Trigger, end, drop end, drop lines | Channel fields at 4, 8, 12, 16, drawn as a step over window *i* |
| Center line and normal range | Channel `center`, `lo` and `hi` |
| Tinted trigger zones | Above trigger and below drop, only while the phase is armed or event |
| Tinted learning stretch | Header phase = learning |
| "Band held" stretch | Header state bit 0 |
| Status strip Learning → Armed → Event | Header phase, learned windows / learning time |
| Horizon fill ("learned from 42 min of data") | Header windows in the learned set / horizon |
| Mode and settings line | Header state bit 1, `k`, `q`, floors, learning time, horizon |
| Event spans and list | EVENT frames, as today |
| Notice marks on the time axis | Notice frames: reason, channel, old and new value |
| Health per channel | Channel health level and ratio, reference center as a dashed line |
| Rule text under the plot | Header and channel fields; the text names the numbers, the viewer computes nothing |

A viewer that receives a v1 baseline STATUS (flags 2) instead keeps drawing it as today. A viewer that receives neither shows the values without a band.

### 8.4 Settings from the viewer

The live view writes text lines to the data port today (`MONITOR`, `FULL`, `START`, `STOP`). The firmware already ignores unknown lines, so new commands are safe with older firmware. v2 adds:

> [!NOTE] Older firmware loses long lines
> Firmware before `0203e07` drops lines longer than 8 characters without an answer ([details](../usb-schnittstellen.md#42-control-commands-on-the-data-port)). Use the shell there.

| Line | Same as on the shell |
| --- | --- |
| `LEARN <seconds>` | `trigger learn` (a new value restarts learning, like `baseline reset`) |
| `MODE FIXED` / `MODE CONTINUOUS` | `trigger mode` |
| `HORIZON <seconds>` | `trigger horizon` |
| `K <x>` | `trigger k` (takes effect at the next window, the learned data stays) |
| `RESET` | `baseline reset` |
| `ACCEPT` | `baseline accept` (planned with stage C) |

- **Allowed at any time**, also during a session. The next band header shows the new values. Planned with stage B: the device also answers with a notice (reason 5, settings changed, or 4, baseline reset).
- **Invalid values** give an ERROR frame that names the setting, for example `error setting out of range: outOfRange monitor.learn_s`.
- The viewer shows the settings controls only after it has seen a v2 header, so it never offers them to firmware that cannot apply them.

### 8.5 Checks in the tools

- **`capture_xyz.py verify`**:
  - Decodes the three STATUS layouts, checks that every window has a complete group, and checks the ordering `drop trigger ≤ drop end ≤ lo ≤ center ≤ hi ≤ end ≤ trigger` where values are finite.
  - Reports `band_groups`, `notices` and missing groups.
  - Keeps accepting v1 recordings.
- **`events.py check`**:
  - Models section 4 and 5 and compares thresholds, verdict bits, events and adoptions, within the documented histogram tolerance.
  - Keeps the v1 model for old recordings, chosen by the STATUS layout found in the file.

## 9. Stages and acceptance

| Stage | Content | Accepted when |
| --- | --- | --- |
| A 🔧 (still sensor accepted) | Window-value statistics (section 4), modes and adjustable learning time and horizon, frames of section 8 except notices, the data-port settings of 8.4, `events.py` and `capture_xyz.py` | Bench, still sensor: no event in 1 h. Knock every 3 s (simulated or tapped): no event after learning (❌ failed 2026-12-16, [known limit](#known-limit-recurring-impacts-of-varying-strength)). Stop for 5 s (open): one drop event that ends. `trigger learn 30s` arms after 30 s |
| B | Pending buffer, adoption, notices | Lasting RMS step of +50 %: events, then one adoption notice after the third max-length event, then quiet. The new level shows in the band |
| C | Reference, health ratio and levels, NVS persistence | Slowly rising RMS (1 % per minute): the adaptive band follows with adoption notices, the health ratio passes 2.0 and a warn notice arrives. After a restart, reference and band are back |

Every stage keeps the formatting and build check (`scripts/check.ps1`), the unit tests and a recording that `capture_xyz.py verify` and `events.py check` accept.

### Known limit: recurring impacts of varying strength

**Stage A does not reliably learn recurring impacts whose strength varies.** In the bench check of 2026-12-16, a person knocked every 3 s during 2 min of learning and 2 min armed (`k` 3, quantile 99 %, full profile). The node started 14 events after arming. `events.py check` accepted the recording, so the firmware follows the specification. The limit is in the threshold rule:

- `hi` is the 99 % quantile. With 120 learned windows it lies just below the strongest learned knock, so a slightly harder knock exceeds it.
- `spread` is the MAD over all windows. Two thirds of them are quiet, so `k × spread` is small compared with the variation between knocks. The knock peaks varied by 33 to 65 % (standard deviation over mean, per axis).

A replay of the same recording with other settings, window checks only:

| Quantile | `k` | Kurtosis trigger | Events |
| --- | --- | --- | --- |
| 99 % | 3 | on | 14 |
| 99 % | 10 to 200 | on | 11 to 12 |
| 99.9 % | 3 | on | 6 |
| 99.9 % | 10 | on | 4, all kurtosis |
| 99.9 % | 3 | off | 3 |
| 99.9 % | 10 | off | 0 |

These settings were chosen after the fact on one recording with hand knocks, so they are no recommendation. Higher thresholds also miss weaker real impacts. The defaults stay unchanged.

**What follows:** a study compared new rules, and rule B was chosen on 2026-12-18 ([explained](impact-threshold-explained.md)). It is in the firmware since 2026-12-19 ([port](impact-rule-firmware.md)); the knock check has not been repeated with it. For a regular impact process, use the [impact rhythm mode](ereigniserkennung.md#8-optional-impact-rhythm-mode). The follow-up replay and proposed bench pilot are in the [Stage A threshold study](../research/stage-a-threshold.md).

## 10. Bandwidth and memory

- Ten STATUS frames per window, about 7 + 24 + 60 bytes each: about 0.9 KB/s. Uncritical over USB. Check against the CAN Edge budget before the gateway forwards them. A gateway that only needs Grafana values may forward the header and the health fields only.
- Learned set for 24 h and nine channels: about 488 KiB including scratch, of which 14 KiB are internal RAM since 2027-01-01 and the rest is PSRAM. The proposal planned an fp16 ring (1.6 MB), and the first version of stage A used float32 (3.3 MiB including scratch). Pending buffers: up to `adopt window` (10 min) × 9 × 4 bytes ≈ 22 KB.

## 11. Open points

- **Operating states:** one band per state (idle, running, product A/B), selected by RMS level or by a signal from the gateway. This is the clean answer for machines with cyclic or switched operation. A learned period [failed on a compressor that switches on demand](../research/load-cycle-model.md#the-recorded-compressor). One band per level was [tested on the PC](../research/state-bands.md): it finds far more sudden changes, but is not ready. A [fixed reference per level](../research/level-reference.md) adds the slow ones.
- **Severity in velocity:** ISO 20816 zones need vibration velocity in mm/s (integrated acceleration, 10 Hz to 1 kHz). A later STATS field.
- **Kurtosis health:** [compared with recordings](../research/health-limits.md) on 2026-12-28. The ratio of 1.5 showed 10 of 19 damaged rig bearings and 1 of 10 in a pulp mill, none of which RMS and peak together miss, and on 5 of these 11 the level had fallen back at the end. Recommended: no health level from kurtosis, only its ratio for display. The decision is open.
- **Who changes settings in production:** the shell, the data-port lines of section 8.4 and the presets. With the gateway, a settings frame from the gateway to the device is needed.
