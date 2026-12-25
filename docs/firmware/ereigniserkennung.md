# Event detection: band, triggers and events

[Project overview](../../README.md) · [How fault detection works](../fault-detection.md) · [Data path and processing](datenpfad-und-verarbeitung.md) · [Shell commands](../usb-schnittstellen.md#shell-commands) · [Baseline v2 design](baseline-v2-design.md) · [Deployment profiles](einsatzprofile.md) · [Live view](../live-view.md)

**Status: in the firmware, checked against the code on 2026-12-25.** This is baseline v2, stage A, with [rule B](impact-rule-firmware.md) for recurring impacts, with settings and band saved in flash.

This page is the reference for what the node does today: which values it computes, how it learns what is normal, when it reports an event and what an event contains. For the wider picture, including what is only planned, start with [how fault detection works](../fault-detection.md).

> [!NOTE] In short
>
> - The node judges **nine values per second**: RMS, peak and kurtosis on each of the three axes. Each of them is called a **channel**.
> - It **learns a band** per channel: a center, a spread and a normal range from `lo` to `hi`.
> - A value above the **trigger** or below the **drop trigger** starts an **event**. The event sends the raw signal at 10 kHz, from up to 10 s before the trigger.
> - By default the band keeps learning. In `fixed` mode it stays frozen after the learning time.
> - An event says "unusual for this machine". It does not say what is broken.

| Question | Section |
| --- | --- |
| What do RMS, peak and kurtosis show? | [1. The nine channels](#1-the-nine-channels) |
| When does the node learn and when does it report? | [2. Phases](#2-phases), [4. Learning modes](#4-learning-modes) |
| How are the limits computed? | [3. The band and its thresholds](#3-the-band-and-its-thresholds) |
| What does an event contain? | [5. Events](#5-events) |
| An event was reported. What now? | [Read an event](#read-an-event) |
| What survives a restart? | [6. After a restart](#6-after-a-restart) |
| How do I check a recording? | [7. Reference model](#7-check-a-recording-against-the-reference-model) |
| What does the detection miss? | [9. Known limits](#9-known-limits) |

## 1. The nine channels

The node cuts the 10 kHz signal of every axis into windows of one second, 10,000 samples each. From each window it computes three values that the detection judges:

| Term | Formula | Unit |
| --- | --- | --- |
| **RMS** | √(Σ(y − μ)² / N) | m/s² |
| **Peak** | max(y<sub>max</sub> − μ, μ − y<sub>min</sub>) | m/s² |
| **Kurtosis** | (Σ(y − μ)⁴ / N) / (Σ(y − μ)² / N)² | none |

`y` are the samples of one axis, `μ` is their mean and `N` = 10,000. Subtracting the mean removes gravity.

![Four synthetic windows of one second. A steady tone has RMS 0.50, peak 0.71 and kurtosis 1.5. Even noise of the same RMS has peak 2.09 and kurtosis 3.0. The same noise with ten short impacts has RMS 0.54, peak 4.87 and kurtosis 7.0. Twice the noise has RMS 1.00, peak 4.18 and kurtosis 3.0.](../assets/signal-features.svg)

*Synthetic signals, computed with the formulas above by [`generate_signal_feature_diagram.py`](../../scripts/generate_signal_feature_diagram.py). The short impacts raise the RMS by only 8 %, but more than double peak and kurtosis.*

**What each value tells you:**

- **RMS is the strength of the vibration over the whole second.** It rises with unbalance, looseness, wear or load. It falls when the machine stops. A short knock hardly changes it.
- **Peak is the largest single deflection.** It rises with knocks and shocks. It also rises when the whole vibration gets stronger, so look at it together with the RMS.
- **Kurtosis is how spiky the signal is, whatever its strength.** A pure sine has 1.5, even noise about 3, and separate short impacts give much more. Early bearing damage and loose parts that knock can show here first. When the impacts become so frequent that they overlap, kurtosis falls again.

These causes are typical, not certain. The same value can have several causes, and none of the three names a part. A weak fault that rings in a narrow frequency band can hide from all three ([research](fehlererkennung-verbessern.md#1-can-a-bearing-fault-hide-from-rms-peak-and-kurtosis)).

**Other values the node computes:**

| Term | Definition | Unit | Used for |
| --- | --- | --- | --- |
| Mean | μ, the static part: gravity, tilt and sensor offset | m/s² | Sent in STATS, reference for the 100 ms peak |
| Minimum, maximum | Smallest and largest sample of the window | m/s² | Sent in STATS |
| 100 ms peak | Largest deviation of 1,000 samples from the mean of the last full window | m/s² | [Fast path](#5-events) for short impacts |
| Spectrum | Amplitude per 2.44 Hz bin, averaged with Welch's method | m/s² | Display and recording only, not judged ([data path](datenpfad-und-verarbeitung.md#7-welch-spectrum-and-fft)) |
| Impact strength | RMS of the second difference over the first 2 ms of an impact | m/s² | Only in the optional [rhythm mode](#8-optional-impact-rhythm-mode) |

The **crest factor**, peak divided by RMS, is common in vibration analysis. The node does not compute it, but you can get it from STATS. How the sums are formed on the ESP32 is described in the [data path, section 6](datenpfad-und-verarbeitung.md#6-window-statistics).

## 2. Phases

```mermaid
stateDiagram-v2
    direction LR
    [*] --> learning: first start or learning reset
    [*] --> armed: saved band restored
    learning --> armed: learning time and 30 windows
    armed --> event: beyond a trigger
    event --> armed: quiet, max length or session end
    armed --> off: trigger off
    off --> learning: trigger on, band not ready
    off --> armed: trigger on, band ready
```

| Phase | Learns | Reports |
| --- | --- | --- |
| `learning` | Every finite window value | Nothing |
| `armed` | Continuous mode: every value inside the end lines. Fixed mode: nothing | Events |
| `event` | Nothing. Band and thresholds are **held** (`holding`) | The running event |
| `off` | Every finite window value, also in fixed mode | Nothing |

> [!WARNING] `trigger off` does not pause learning
> While triggers are off, the node learns everything, faults included, and even a frozen band changes. After `trigger on` it can be armed at once with what it saw meanwhile. Run `baseline reset` before you rely on the band again.

The shell command `events` shows the phase, the learning progress and the active event. The [live view](../live-view.md) shows the same information from the data port.

## 3. The band and its thresholds

![One channel over 60 windows. A slow load cycle stays inside the normal range between lo and hi and is learned. Two windows above the trigger start an event, which ends after two quiet windows. The four threshold lines sit k spreads or k/2 spreads outside lo and hi.](../assets/band-thresholds.svg)

*Example levels, not a measurement. The lines follow the rule of the firmware. Drawn by [`generate_band_diagram.py`](../../scripts/generate_band_diagram.py) with the numbers of the [design note](baseline-v2-design.md#4-definitions).*

From the learned values of a channel the firmware computes four numbers:

| Term | Definition | Meaning |
| --- | --- | --- |
| `center` | Median | The usual level |
| `lo` | Quantile `1 − q`, by default 1 % | Lower edge of the normal range |
| `hi` | Quantile `q`, by default 99 % | Upper edge of the normal range |
| `spread` | 1.4826 × MAD | How much the values scatter |

The **MAD** (median absolute deviation) is the median distance of the values from their center. The factor 1.4826 makes it equal to the standard deviation for normally distributed values. A few outliers hardly change it.

The four lines follow from these numbers and three settings:

| Term | Formula | Meaning |
| --- | --- | --- |
| Trigger | `max(hi + k × spread, floor)` | A value above it starts an event |
| End | `max(hi + k/2 × spread, 0.8 × floor)` | Values below it are quiet again |
| Drop end | `lo − k/2 × spread` | Values above it are quiet again |
| Drop trigger | `lo − k × spread` | A value below it starts a drop event |

| Setting | Default (`machine`) | Range | Shell |
| --- | --- | --- | --- |
| Margin `k` | 3 spreads | 0.5 to 20 | `trigger k 3` |
| Quantile `q` | 99 % | 90 to 99.9 % | `trigger quantile 99` |
| Floor RMS | 0.1 m/s² | 0 or more | `trigger floor rms 0.1` |
| Floor peak | 0.5 m/s² | 0 or more | `trigger floor peak 0.5` |
| Floor kurtosis | 6 | 0 or more | `trigger floor kurt 6` |

The settings `pre`, `post` and `max` shape an event, not the band. They follow in [section 5](#5-events).

- **The band starts at the edges of the normal swing.** A slow load cycle lies inside it and is learned instead of reported. `k` only adds a margin outside.
- **The floor is the lowest possible trigger.** It keeps a very quiet machine from reporting tiny changes. On the quiet bench the floor decides, not the band.
- **Drops** catch a machine that stops or runs empty. A channel can only drop when drops are on (default) and its center is at or above a floor greater than zero. Otherwise both drop lines are −infinity.
- **During learning nothing is reported.** The lines you see from about 12 s on are provisional. They count once the node is armed.
- **Presets** set all of this for a mounting position ([table](einsatzprofile.md#1-presets)).

<details>
<summary>How and when the band is recomputed</summary>

- The firmware keeps the newest 3,600 accepted values per channel exactly. Older hours are kept as histograms. With a horizon above 3,600 values, only the current, unfinished block is read exactly; all finished blocks come from their histograms ([the learned set, explained](../research/hybrid-lernset.md)).
- After every 10 learned windows a low-priority `band` task on core 0 computes a new band. In continuous mode it uses the last `horizon` values, in fixed mode the values of the learning time, in both cases at most 24 h.
- A result applies exactly two windows after the request, so `events.py` can replay it window by window. A late result applies when it arrives and counts as `late` in `events`.
- During an event a new band waits and applies at the first window after the event.

</details>

## 4. Learning modes

| Mode | Behaviour | Use for |
| --- | --- | --- |
| `continuous` (default) | Learns for the learning time, then keeps learning every value inside the end lines | Machines whose normal level drifts slowly |
| `fixed` | Learns for the learning time, then freezes the band | Bench tests and machines with one steady state |

- **Learning time:** 30 s to 7 days, default 1 h (`trigger learn 10m`). The node arms after the learning time **and** at least 30 learned windows. The learning time should cover everything that is normal, for example several full load cycles.
- **Horizon:** how far the continuous band looks back, 1 min to 24 h, default 1 h (`trigger horizon 6h`). It counts accepted values, so it covers more clock time when windows are left out.
- **Start again:** `baseline reset` starts learning anew. So does a **new** value of `trigger learn` or `trigger mode`; the same value again does nothing.
- **Prefer the shell for these settings.** The data port has commands for them too, but firmware before `0203e07` drops every line longer than 8 characters without an answer ([details](../usb-schnittstellen.md#42-control-commands-on-the-data-port)).

> [!WARNING] A continuous band follows a slow fault
> A value that creeps up stays inside the end lines, is learned and moves the trigger up with it. In a replay the band took in 83 to 100 % of a slow rise and reported nothing ([research](fehlererkennung-verbessern.md#2-does-a-slowly-worsening-machine-look-normal)). Choose "Slow rise" in the figure of section 3 on the website to see it. The planned answer is a [fixed health reference](baseline-v2-design.md#6-reference-and-health), which is not in the firmware.

## 5. Events

1. **Start.** A window value beyond its trigger or drop trigger starts an event. If several channels cross at once, the one that lies the most spreads beyond its threshold names the event.
2. **Fast path.** Every 100 ms the node also compares the peak of the last 1,000 samples with the peak trigger. This reports a short impact without waiting for the end of the second. It only looks for rises.
3. **During the event** band and thresholds are held. Every window with a value outside the end lines restarts the count of quiet windows.
4. **End.** The event ends as soon as one of these is true:
   - `post` windows in a row (default 2, 1 to 60) had every channel between its end lines and no 100 ms peak above the peak end line.
   - The event has lasted `max` seconds (default 30, 1 to 600). This is checked at the end of each window.
   - The recording stopped.
5. **Raw data.** The node keeps the last 26 s of the 10 kHz signal in memory. An event sends it from `pre` seconds before the trigger (default 2, at most 10) to the end of the event, as RAW stream 1. Consecutive events never send the same sample twice.

**How long is a clip?** With the defaults an event from a window check lasts at least 5 s: 2 s before, the second that triggered and two quiet seconds. An event from the fast path lasts at least 4.1 to 5 s, depending on when in its second the impact came.

The EVENT frame carries the channel, the value, the band center and MAD, the threshold and the raw range ([frame layout](../usb-schnittstellen.md#41-raw-mode-frame-format-v1)). After every window the data port also sends the band that judged it ([band group](../usb-schnittstellen.md#baseline-status)), so a viewer draws exactly the lines the node used.

### Read an event

> [!NOTE] Not tried on a real machine yet
> The table follows from the formulas and from bench recordings with knocks. The causes are typical ones, not a diagnosis.

1. **Find the event.** In the [live view](../live-view.md#what-you-see) the panel **Events** lists channel, reason, value against threshold, duration and why it ended. For a recorded file use **Open recording** there. On the shell, `events` only counts them.
2. **Read channel and reason:**

   | The event shows | It says | Check first |
   | --- | --- | --- |
   | **RMS** above its trigger | The vibration was stronger for the whole second | Did speed, load, tool or material change? If not, unbalance, looseness and wear are typical |
   | **Peak**, RMS as usual | One or a few short knocks | Was somebody at the machine, did a part fall? Does it come back? |
   | **Peak** and RMS both high | The whole vibration is stronger, and the peak rises with it | As for RMS |
   | **Kurtosis** | Short impacts stand out from an otherwise even signal | Measure the time between the impacts in the clip. An even spacing points to something that turns or cycles |
   | Any channel **below its drop trigger** | The vibration is weaker than ever learned | Does the machine stand or run empty? Is the sensor still fixed? If stops are normal: `trigger drop off` |
   | It ended at the **maximum length**, and the next one follows | A new level that stays. The node does not learn it by itself | Step 5 |
   | The same kind **again and again** on a machine that knocks | Probably the [known limit](#9-known-limits) for impacts of varying strength | Compare the clips. If they look like normal operation, it is a false event |

   An event names only the channel that lies furthest outside. **Trigger lines per channel** in the live view shows the others.
3. **Open the clip.** Select the event: **Signal** shows the raw data from before the trigger to the end.
4. **Compare it** with the clip of another event or with a recording from normal operation under the same speed and load.
5. **Decide:**

   | Finding | Do |
   | --- | --- |
   | The cause is known and over | Nothing. The windows of an event are not learned |
   | The machine now runs differently for good, and a fault is ruled out | `baseline reset` while it runs normally, then keep the node running until it is [armed and the band is saved](einsatzprofile.md#first-day-on-a-machine) |
   | It comes back, and nobody knows why | Record one minute at full rate, keep the files and have the machine inspected |

> [!WARNING] Do not learn a fault away
> After `baseline reset` the node takes the present state for normal. If the cause is a fault, it stays silent from then on.

An event never names a part. For bearings the [bearing diagnosis](bearing-core.md#on-the-node-the-diagnosis-in-the-background) runs on trial beside the events, only after `bearing on`. It starts no event and changes none.

## 6. After a restart

Settings and the learned band are saved in flash ([details](einsatzprofile.md#3-saved-settings-and-band)):

- A saved band is restored only if range, learning time, mode, horizon, quantile and the setting of rule B (`trigger impact`) are unchanged. The node is then armed from the first window, and the band header sets state bit 5 (value 32).
- In continuous mode learning goes on in the background. A new band replaces the restored one after a full new learning time. In fixed mode the restored band stays until learning is started anew.
- `store forget` erases settings and band; the defaults apply after the next restart. **Restart right after it:** a running node can save its band again.

> [!NOTE] A learning reset also erases the saved band
> `baseline reset` discards the band in use and erases the copy in flash. If the node restarts before the new band is learned, it learns again from the start. Keep the node running until `events` shows the phase `armed` and `store` a write of the band. Firmware before 2026-12-24 brought the old band back, armed.

## 7. Check a recording against the reference model

[`scripts/events.py`](../../scripts/events.py) is a second implementation of the same rules in Python. It replays the STATS frames of a recording and compares every event, threshold and band with what the device sent.

1. On the shell, set the learning time, for example `trigger learn 2m`, then start anew with `baseline reset`. The model assumes that learning started with the recording.
2. Record:

   ```powershell
   .venv\Scripts\python scripts\capture_xyz.py record COM12 events.xyz --seconds 300 --profile monitoring
   ```

3. Check. The command ends with an error if an event, a limit or a learned window differs:

   ```powershell
   .venv\Scripts\python scripts\events.py check events.xyz
   ```

- `pre`, `post` and `max` must have their defaults, or pass the same values as options. The band settings come from the recording.
- A monitoring recording has no sensor raw stream, so its fast path and event raw data are reported as unchecked.
- Decisions within 0.5 mm/s² of a threshold count as ambiguous instead of failing, because the reference resampler runs in float64 and the ESP32 in float32.
- The setup of the `.venv` with numpy is in [USB interfaces, section 4.4](../usb-schnittstellen.md#44-statistics-and-spectra-at-10-khz).

## 8. Optional impact rhythm mode

**Experimental, off by default and in every preset.** It watches a regular impact, such as a press stroke, for extra, missing or changed impacts.

<details>
<summary>How to use it and what it does</summary>

1. Start a capture with only the expected impacts present.
2. Enable the mode with `trigger rhythm <value>`. The value is a second-difference threshold in m/s² that detects the expected impacts above the background noise. `0` turns the mode off.
3. Once `events` shows at least ten training impacts, confirm the good run with `trigger accept`. If the last impact is too old or the intervals are unstable, `events` shows `training rejected`.

| Rule | Value in [impact_rhythm.cpp](../../main/impact_rhythm.cpp) |
| --- | --- |
| Interval that can be learned | 100 ms to 300 s, from the last 64 impacts at most |
| Scatter allowed while learning | 25 ms or 10 % of the interval, whichever is smaller |
| Time tolerance afterwards | Learned scatter + 3 ms, at least 12 ms |
| Impact strength | RMS of the second difference over the first 2 ms after the detector crosses its threshold |
| Strength tolerance | Learned scatter + 0.03 m/s², at least 0.12 m/s² |
| Strength alarm | One deviation beyond twice the tolerance, or two small ones in a row |
| End of an "extra impact" incident | No extra impact for 10 s or three intervals, whichever is longer |

- An impact is matched by time first, then by strength. Only accepted normal impacts update the learned rhythm, and only within narrow limits around the confirmed reference.
- An extra impact increments the `extra` counter and never becomes part of the reference.
- The mode replaces the peak and kurtosis triggers. RMS monitoring continues.
- The confirmed rhythm holds for the current capture. After a new capture, `baseline reset` or a new threshold, confirm a new good run. The threshold itself is saved with the settings.

On the data port:

- EVENT flags 8 = extra impact, 16 = missing impact, 32 = strength alarm. The start index is the detected peak sample, or the predicted sample for a missing impact. The baseline, MAD and threshold fields are zero.
- A further reason during an open clip is added to its end flags.
- The band header sets state bit 4 while the mode is on.
- `capture_xyz.py verify` checks frame and sample integrity. `events.py check` models the ordinary triggers and [impact rule B](impact-rule-firmware.md), not the rhythm mode.

</details>

## 9. Known limits

| Limit | What happens | Planned answer |
| --- | --- | --- |
| Recurring impacts of varying strength, with rule B off | Every impact a little harder than the learned ones is an event: 14 events in 135 armed seconds in the bench check ([details](baseline-v2-design.md#known-limit-recurring-impacts-of-varying-strength)) | [Rule B](impact-threshold-explained.md): on in the preset `machine`, otherwise `trigger impact 4`. Not yet checked with real impacts on the board |
| Slow growth | The continuous band learns it | [Fixed health reference](baseline-v2-design.md#6-reference-and-health) (stage C) |
| Lasting new level | One event of `max` length after another, because event windows are not learned. It stops only when learning is started again (`baseline reset`) | [Adoption with a notice](baseline-v2-design.md#5-learning-rules) (stage B) |
| Several normal states, for example idle and load | One band covers all of them and becomes wide | One band per operating state ([plan](einsatzprofile.md#4-planned-operating-states-and-context)) |
| Cause of the event | Not answered | [Bearing diagnosis](../bearing-diagnosis.md), research |

How often the detection reported without a known cause, and what it found so far, is collected in [how good is it](../fault-detection.md#how-good-is-it).

## Related pages

- [Shell commands](../usb-schnittstellen.md#shell-commands): every `trigger`, `baseline` and `events` command with its range
- [Deployment profiles](einsatzprofile.md): presets with their `k`, quantile, floors and horizon
- [Live view](../live-view.md): the **Detection** panel draws the band, and a simulator demonstrates triggers without hardware
- [Baseline v2 design](baseline-v2-design.md): the specification, the frame layouts and the planned stages B and C
- [The learned set, explained](../research/hybrid-lernset.md): how 24 h of learned values fit into memory
- [Improving fault detection](fehlererkennung-verbessern.md): what the research found and what the project adopts next
- [Detection architecture](detection-architecture.md): how node, gateway and server share the work
