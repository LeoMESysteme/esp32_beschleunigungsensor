# Stage C prototype: fixed health reference and slow trend detector

[Project overview](../../README.md) · [Baseline v2 design](../firmware/baseline-v2-design.md) · [Detection architecture](../firmware/detection-architecture.md) · [Improving fault detection](../firmware/fehlererkennung-verbessern.md) · [Research report](detection-improvements.md)

**Research prototype · 14 December 2026 · Python only, no firmware change, no board test**

The prototype is [`scripts/research/stage_c.py`](../../scripts/research/stage_c.py) with unit tests in [`tests/test_stage_c.py`](../../tests/test_stage_c.py). It runs beside the stage A model of [`events.py`](../../scripts/events.py) on the per-window channel values (X/Y/Z × RMS, peak, kurtosis, one window per second).

## In short

- **What it is.** At the end of the first learning, each channel freezes a health reference: `center`, `spread`, `lo` and `hi` of the learned set, the same numbers as stage A's first band. Every window then feeds a normalised, clipped deviation from that reference into an **EWMA** and **two one-sided CUSUMs**. They raise **drift notices** (time, channel, rise or fall, size). They never trigger raw data.
- **Quiet data: 0 false notices in 51 h** (24 h quiet test, a 25 h block bootstrap of the bench recordings, the 70 and 120 min recordings). With zero notices in 51 h, the 95 % upper bound of the rate is about 0.06 per hour. A knock every 3 s for 30 min gave no notice either, while stage A raised 608 events.
- **The 24 h quiet test drifts by itself.** The quiet RMS rose by about **+9 % (X) and +12 % (Y)** over the day with the sensor at rest. That is 13 to 17 stage A spreads. A detector scaled by the spread alone would report it. The prototype therefore measures deviations in steps of at least 5 % of the reference level and needs **+20 %** before it reports. This natural drift used up 63 % of the limit.
- **Detection on injected drifts (recommended parameters):**

  | Injected change | Stage C notice | Stage A alone | Health ratio ≥ 2.0 (design default) |
  | --- | --- | --- | --- |
  | Step +30 % in RMS and peak | **56–60 s** (CUSUM) | Without floors: an event every 30 s for ever, center adopts nothing. With the default floors: no response to the step | never |
  | Linear 2× per 24 h | **2.9–4.8 h**, at +12 to +20 % | Absorbs 99–122 % of the change; scattered peak events above the floor | 19.8 h or never |
  | Resonance growing in Y, RMS 2× after 12 h | **5.5–6.8 h**, at +13 to +20 % | Absorbs 91 % | 12.2–12.5 h |

- **Firmware cost (calculated):** about 52 bytes of RAM and 24 bytes of NVS per channel, about 0.5 KB RAM in total, and about 1.5 µs per window at 240 MHz. The state is int32 and the firmware can reproduce it bit-exactly ([why](#bit-exact-arithmetic)).
- **Recommendation:** add the detector to stage C with the parameters below, as STATUS fields and two new notice reasons. Keep the health ratio of the design for the long-term levels. Calibrate the 20 % limit on the first field recordings before operators see the notices.

## Method

| Step | What the prototype does |
| --- | --- |
| Reference | `events.band_stats` over the first `learn_s` finite windows (stage A learning rule 1), so `center`, `spread`, `lo`, `hi` match stage A's first band bit for bit. Then per channel `scale = max(spread, 0.05 × center)`, `inv = 1 / scale` (float32) and `bias`, the mean of the clipped deviation over the learned set |
| Deviation | `z = clamp(rint((x − center) × inv × 256), ±clip × 256)`, int32 in Q8 fixed point. `u = z − bias` |
| EWMA | `E += u − (E >> shift)`, `e = E >> shift`. Weight 2^−shift, half-life ln 2 × 2^shift windows |
| CUSUM | `S_up = clamp(S_up + u − k, 0, 2h)`, `S_down = clamp(S_down − u − k, 0, 2h)` |
| Notice | Starts when `e ≥ limit` or `S_up ≥ h` (falls mirrored). Ends when the CUSUM is back at 0 and `e < limit / 2` |
| Size | The EWMA, or for a CUSUM notice the CUSUM estimate `k + S / n` (n windows since S left 0), as a change relative to the reference center. It saturates at the clip (±40 %) |

Design choices:

- **Allowance equal to the limit.** The CUSUM only collects the part of the deviation beyond the actionable size, so slow small changes such as the noise floor drift never accumulate. For a step of size d above the limit it reports after h / (d − limit) windows: 120 / (6 − 4) = 60 windows for +30 %.
- **Clip at twice the limit.** One window can add at most one limit to the CUSUM. A knock every third window then averages below the allowance. Stage A remains responsible for impacts.
- **Bias.** Peak values are skewed. Removing the mean of the clipped learned deviations gives a healthy series a zero mean.
- **Stage A beside it** is the window-level replay of the stage A band and event hold (`run_stage_a`), without the 100 ms fast path, with the v2 defaults (k 3, q 0.99, continuous, learning and horizon 1 h, drops on). Stage B adoption is not modelled because it is not implemented yet.

Synthetic drifts are multiplied into the RMS and peak of all three axes (kurtosis unchanged), as in the [compact learned set study](compact-learned-set.md). They start 10 min after the reference freezes. Two carriers: the real 24 h quiet test, which includes its natural drift, and a 25 h block bootstrap of random 10 min chunks of the 70 and 120 min quiet recordings, which has no drift. The resonance adds a sine to Y only: noise variance s² plus sine variance v gives RMS √(s² + v), kurtosis (3s⁴ + 6s²v + 1.5v²) / (s² + v)² and, approximately, peak √(peak² + 2v). Its variance doubles every 2 h and the RMS reaches 2× after 12 h. Knocks replace every third window for 30 min with one of the 14 tap windows of `stage3-tap-20261204.xyz` (peak above three times the recording's median).

Reproduce from the repository root (the recordings are local, under `docs/lokal/`):

```powershell
.venv\Scripts\python.exe -m scripts.research.stage_c docs\lokal\aufnahmen --quiet24 docs\lokal\ruhetest\quiet-24h-20261211.xyz --sweep --out stage-c.json
```

## Results

### Quiet recordings

| Recording | Learning | Exposure after learning | Stage C notices | Largest EWMA / limit | Largest CUSUM / h | Stage A events |
| --- | --- | --- | --- | --- | --- | --- |
| `v2a-quiet-70min` | 10 min | 1.0 h | 0 | 0.04 (X peak) | 0.02 | 0 |
| `prov-quiet-default-120min` | 10 min | 1.8 h | 0 | 0.05 (Z peak) | 0.03 | 2 |
| `prov-quiet-default-120min` | 1 h | 1.0 h | 0 | 0.05 (X peak) | 0.03 | 2 |
| `quiet-24h-20261211` | 1 h | 23.1 h | 0 | **0.63 (Y RMS)** | 0.10 | 12 (0.5 /h) |
| Block bootstrap, 25 h | 1 h | 24.0 h | 0 | 0.08 (X peak) | 0.03 | 28 (1.2 /h) |
| 24 h quiet test + knock every 3 s for 30 min | 1 h | 23.1 h | 0 | 0.68 (Z peak) | 0.10 | 608 |
| Block bootstrap + knock every 3 s for 30 min | 1 h | 24.0 h | 0 | 0.67 (Z kurtosis) | 0.06 | 628 |

The 70 and 120 min recordings learn for 10 min as well, so that they leave more than a few minutes of exposure. The tap recording itself is only 300 windows long and too short for a reference, so it serves as the source of the knock windows.

The 24 h quiet test is the critical case. Its hourly median of X RMS went from 0.0530 to 0.0578 m/s² and Y RMS from 0.0487 to 0.0547 m/s², rising mostly in the first five hours (from 18:00) and again towards the end, with the sensor at rest. The cause is open (temperature, supply, the room). In the field, the same effect will add to real changes, so the limit must stay well above it.

### Injected drifts

Recommended parameters. "Change at notice" is the injected change at that moment. On the real carrier the natural drift comes on top, which is why stage C reports there at +12 % injected.

| Case | Carrier | Stage C first notice | Change at notice | Detector, channel | Stage A first event (floors / no floors) | Stage A events per hour after onset (floors / no floors) | Stage A center absorbed | Health ratio ≥ 2.0 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Linear 2× / 24 h | 24 h quiet test | 10,279 s (2.9 h) | +11.9 % | EWMA, Y RMS | 1,540 s / 821 s | 3.4 / 5.2 | 122 % | 71,122 s (19.8 h) |
| Step +30 % | 24 h quiet test | **56 s** | +30 % | CUSUM, X RMS | 821 s / 1 s | 1.6 / 120 | 151 % / 0 % | never |
| Resonance in Y | 24 h quiet test | 19,659 s (5.5 h) | +12.6 % | EWMA, Y RMS | 1,540 s / 1,540 s | 0.13 / 0.7 | 91 % | 44,098 s (12.2 h) |
| Linear 2× / 24 h | Block bootstrap | 17,328 s (4.8 h) | +20.1 % | EWMA, Y RMS | 2,012 s / 957 s | 12.5 / 21.7 | 99 % | never (23.8 h) |
| Step +30 % | Block bootstrap | **60 s** | +30 % | CUSUM, X RMS | 2,012 s / 1 s | 0.8 / 120 | 102 % / 0 % | never |
| Resonance in Y | Block bootstrap | 24,368 s (6.8 h) | +20.4 % | EWMA, Y RMS | 2,012 s / 1,562 s | 0.8 / 1.8 | 91 % | 44,996 s (12.5 h) |

How to read the stage A columns:

- **With the default floors**, stage A cannot see any of these changes in RMS. The RMS floor of 0.1 m/s² is twice the quiet RMS, and the peak floor of 0.5 m/s² is 2.5 times the quiet peak. Its "first events" after the onset are mostly the same scattered peak events it raises on quiet data (0.5 to 1.2 per hour). As the drift raises the peak level, more of them pass the floor: 3.4 and 12.5 events per hour for the linear drift. Each one is a raw-data event, and none of them says "the level is rising".
- **Without floors**, the step +30 % keeps stage A in one maximum-length event after another (120 per hour). Without stage B adoption it never learns the new level. The slow drifts are absorbed: the stage A center ends at 91–122 % of the injected change. Values above 100 % on the real carrier come from its natural drift on top.
- **The health ratio** of design section 6 (stage A center / reference center, warn at 2.0) is correct but late: it never warns for +30 %, and for a doubling it warns only when the doubling is reached.

Each injected case also produced notices for the other affected channels (six for the all-axis cases, three for the resonance: Y RMS, then a Y kurtosis fall 10.6 h and Y peak 13.2 h after the onset). No case produced a notice in an unaffected channel.

### Parameter sweep

On the 24 h quiet test as carrier, `clip = 2 × limit`, `scale_rel` 5 %. All 27 combinations gave 0 quiet notices in 23 h. Delays in seconds after the onset.

| Limit (relative change) | Shift (EWMA half-life) | h | Largest quiet EWMA / limit | Linear 2× / 24 h | Step +30 % | Resonance in Y |
| --- | --- | --- | --- | --- | --- | --- |
| 3 (15 %) | 8 (177 s) | 120 | 0.84 | 7,921 | 41 | 14,208 |
| **4 (20 %)** | **8 (177 s)** | **120** | **0.63** | **10,279** | **56** | **19,659** |
| 4 (20 %) | 6 (44 s) | 120 | 0.64 | 10,099 | 56 | 19,338 |
| 4 (20 %) | 10 (710 s) | 120 | 0.61 | 11,175 | 56 | 20,509 |
| 4 (20 %) | 8 (177 s) | 60 | 0.63 | 10,279 | 29 | 19,659 |
| 4 (20 %) | 8 (177 s) | 240 | 0.63 | 10,279 | 116 | 19,659 |
| 6 (30 %) | 8 (177 s) | 120 | 0.42 | 17,581 | 819 | 25,631 |

- **The limit decides almost everything.** For slow drifts the notice comes when the change passes the limit; the EWMA half-life adds only minutes. A limit of 15 % leaves only 16 % margin to the natural drift of the quiet test; 20 % leaves 37 %.
- **h only matters for steps.** At limit 6 the +30 % step equals the allowance, so the CUSUM cannot fire and the EWMA has to cross 30 %, which it approaches only slowly.

## Recommended parameters

| Parameter | Value | Meaning |
| --- | --- | --- |
| `learn_s` | Stage A learning time (1 h) | The reference freezes at the end of the first learning, or on `baseline accept` |
| `scale_rel` | 5 % for RMS, peak and kurtosis | Smallest deviation step relative to the reference center |
| `limit` | 4 (= +20 % for RMS) | EWMA limit and CUSUM allowance, in scale steps |
| `clip` | 8 | Largest deviation one window can contribute |
| `shift` | 8 | EWMA half-life 177 s |
| `h` | 120 | CUSUM decision interval: +30 % is reported after 60 s |
| Falls | On | A falling level (sensor loosened, machine changed) is reported too |

Treat 20 % as the bench value. For rail vehicles with strong speed dependence, use it only per operating state ([design section 11](../firmware/baseline-v2-design.md#11-open-points)), or raise the limit to 6 (30 %) until a field recording sets it.

The acceptance test of [design section 9](../firmware/baseline-v2-design.md#9-stages-and-acceptance) (RMS rising 1 % per minute) would give a notice after about 24 min (calculated: the change passes 20 % after 20 min, and the EWMA and the CUSUM need about 4 more minutes), long before the ratio can pass 2.0 after 100 min at the earliest.

## Bit-exact arithmetic

- **Reference:** `events.band_stats` already matches the firmware band task (float32 values, double interpolation weights). `scale = max(spread, F32(0.05) × center)` and `inv = 1 / scale` are single IEEE float32 operations.
- **Per window:** one float32 subtraction, one multiplication by the stored `inv`, a multiplication by 256 (exact) and `lrintf` (round to nearest even in the default rounding mode). No multiply-add can fuse here, because the subtraction comes before the multiplication. The firmware must not be built with `-ffast-math`.
- **State:** int32 addition, clamping, comparison and arithmetic right shift, defined for negative values since C++20. All values stay far inside int32: |E| ≤ 2048 × 2^8, CUSUMs ≤ 2h × 256 = 61,440. The Python model keeps them in Python ints, whose `>>` is also arithmetic. A unit test compares it step by step with an independent NumPy int32 implementation.
- **Bias:** a sum of int32 values over at most 86,400 windows (fits int64), divided with truncation toward zero as in C.
- The notice size is a float32 product for the report only and does not feed back into the state.

## Cost on the ESP32-S3

Calculated, to be measured on the board.

| Item | Per channel | Nine channels |
| --- | --- | --- |
| RAM: reference (center, spread, lo, hi, scale, inv as float32, bias as int32) | 28 bytes | 252 bytes |
| RAM: state (EWMA accumulator, two CUSUMs and their run lengths as int32, notice start and flags) | 24 bytes | 216 bytes |
| NVS: reference without `inv` | 24 bytes | 216 bytes plus a 32-byte header (layout version, parameters, time taken, learned windows, reference version, CRC) |
| CPU per window | about 40 cycles | about 360 cycles, 1.5 µs at 240 MHz, 0.00015 % of one core at 1 Hz |
| CPU at freeze | one pass over the learned set for the bias (3,600 values per channel at the default learning time) | a few ms once, in the band task |

## What the firmware change would look like

### Frames

- **Channel STATUS** (flags 8) has 12 reserved bytes at offset 48. Use them for the trend: EWMA (`f32`, scale steps), CUSUM up (`f32`) and CUSUM down (`f32`), both in scale steps, NaN without a reference. Bit 0x80 of the health byte (offset 3) marks an active drift notice. This keeps the layout length; raise the band header layout version to `2`.
- **Notice STATUS** (flags 16): two new reasons. `6` drift notice started, `7` drift notice ended. Offset 3 holds direction and detector: bit 0 rise, bit 1 fall, bit 2 EWMA, bit 3 CUSUM. Old value: reference center. New value: estimated current level, `center × (1 + size)`. The reserved bytes take the EWMA (`f32`) and the size in percent (`f32`). The notice refers to the window in which it started; it carries no raw data.
- `events.py check` would replay the detector with `stage_c.Detector` and compare the STATUS fields exactly, as it does for the band.

### NVS

One blob `health_ref` per operating state (one for now), written only when the reference changes: on freeze, `baseline accept` and `baseline reset all`. The layout is in the cost table above. After a restart the reference is restored, `inv` recomputed, and EWMA and CUSUMs start at 0. A short warm-up after the restart is acceptable; persisting the trend state would add flash writes for little gain. A reference from a different layout or parameter set is discarded with a notice of reason 3.

### Shell

| Command | Meaning |
| --- | --- |
| `health` | Print the reference (age, version, learned windows) and, per channel, ratio, EWMA, CUSUMs and the active notices |
| `health drift <limit%> [h]` | Limit as relative change (sets `limit = limit% / scale_rel`) and the CUSUM interval. Default `20 120` |
| `health drift off\|on` | Disable or enable the notices; the statistics keep running |
| `health falls on\|off` | Report falling levels |
| `baseline accept` | Freeze a new reference from the current learned set and reset the trend state (already planned) |

### Gateway and CAN Edge

- The node sends the trend fields every window and the drift notices as events. A gateway that only forwards a few values per second can forward the header, the ratio and EWMA per channel, and every notice frame. Notices are rare (zero in 51 quiet hours), so they cost nothing on the CAN Edge budget.
- The gateway stores the EWMA and the ratio for the long trends in Grafana (days and weeks, [design section 6](../firmware/baseline-v2-design.md#6-reference-and-health)), joins notices with the operating state and decides whether a notice becomes a maintenance message.
- The gateway can own the reference ([architecture, section 3.2](../firmware/detection-architecture.md#32-where-state-lives)): it keeps versions and approvals and, later, pushes a versioned reference per operating state to the node through the settings frame. The node keeps its local copy, so the notices still work when the link is down.
- A notice should open a short clip request on the gateway side if a technician wants raw data. The node itself never records raw data for a drift notice.

## Limits of this study

- Python replays of recorded window values. The firmware cost is calculated, not measured.
- Quiet bench data only. A running machine has operating states and much larger natural variation; the 20 % limit is a bench value.
- The synthetic drifts are multiplicative and simple. The resonance model approximates peak and kurtosis.
- Stage A runs without the 100 ms fast path and without stage B adoption, so its event counts after a step are an upper bound.
- The cause of the natural RMS drift in the 24 h quiet test is unknown. The 26 h test that is running now would give a second day.

## Sources

- [Baseline v2 design: reference and health](../firmware/baseline-v2-design.md#6-reference-and-health), [stages](../firmware/baseline-v2-design.md#9-stages-and-acceptance)
- [Research report: slow drift and adaptation](detection-improvements.md#slow-drift-and-adaptation) and its prototype [`scripts/research/trends.py`](../../scripts/research/trends.py)
- [NIST EWMA control charts](https://www.itl.nist.gov/div898/handbook/pmc/section3/pmc324.htm) · [NIST CUSUM control charts](https://itl.nist.gov/div898/handbook/pmc/section3/pmc323.htm)
