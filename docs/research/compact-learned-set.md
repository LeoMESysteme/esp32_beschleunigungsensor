# Compact learned set

[Project overview](../../README.md) · [The same idea, explained with pictures](hybrid-lernset.md) · [Event detection](../firmware/ereigniserkennung.md) · [Baseline v2 design](../firmware/baseline-v2-design.md#4-definitions)

**Status, 2026-12-22: finished, and the recommended hybrid is in the firmware.** "Today" and "stage A" in this report mean the firmware before that change, which kept all 24 h as float32 values.

Can a much smaller structure replace the 3.3 MiB learned set (scratch included) of baseline v2 and still give the same band? This report compares the candidates, gives their errors and explains the choice. The prototype and its evaluation are in [`scripts/research/compact_learned_set.py`](../../scripts/research/compact_learned_set.py), with unit tests in [`tests/test_compact_learned_set.py`](../../tests/test_compact_learned_set.py). The recommendation is implemented in [the firmware](../../main/monitor_learned_set.cpp) and [the replay](../../scripts/learned_set.py). The measurements and CPU estimates below describe the prototype.

| | Research layout | Firmware |
| --- | --- | --- |
| Per channel, 24 h | 44.1 KiB | 49.3 KiB with 600 spare values and two spare blocks |
| Nine channels | 397 KiB | 444 KiB, plus 44 KiB shared scratch: **488 KiB** |

## In short

- **Recommendation: a hybrid.** Keep the newest hour exactly as float32 values (3,600 values, 14 KiB). Summarise every older hour as a sparse histogram with log-spaced bins, 256 per octave, taken straight from the float32 bit pattern. That is **44 KiB per channel** for a 24 h horizon instead of 375 KiB (ring plus scratch share), so **about 400 KiB for 9 channels instead of 3.3 MiB**.
- **Horizons up to 1 h** (the default horizon, and fixed mode with up to 1 h of learning) **stay bit-identical** to stage A, because the raw hour is the exact set.
- **Longer horizons:** across 4.7 million judged windows (real recordings and synthetic 24 h series), the hybrid changed **10 decisions with the default floors** and 67 with the floors set to zero. Center, lo and hi stay within 0.3 % of the exact float64 values. The spread is at most 3.8 % off, typically 0.3 %. The trigger line moved by at most 0.83 spreads, and that happened only where `hi` sat in a heavy impact tail.
- **fp16 is not the safe choice it looked like.** The RMS channels of the bench spread over only about 0.7 % of their value, so one fp16 step is about 1/8 of a spread. The spread was up to 10 % off on real data. Values below 6·10⁻⁵, such as band energies, fall into fp16's subnormal range: the spread was then up to 207 % off and 7,722 decisions changed.
- **Rank sketches are out.** Block summaries that keep order statistics and interpolate between them, a KLL or t-digest style, invent values in the gap between two machine states or between the quiet body and impacts. On the bimodal series the center moved by up to 108 %, and in the impact tail `hi` moved by up to 149 %.
- **The 24 h numbers are synthetic.** They come from series built from the 70 min and 120 min quiet recordings.

> [!NOTE] Checked later on the bench
> In a run with a horizon of 24 h, which uses the hour blocks, device and replay agreed in all 72,474 windows, but it stopped after 20.13 h. A 24 h run with a horizon of 1 h, which uses only the exact values, agreed in all 86,741 windows ([log](fault-detection-visualization-brief.md#3-current-limits-and-bench-results)). A completely full 24 h horizon has not been checked on the board.

## What the learned set must deliver

[Section 4 of the design](../firmware/baseline-v2-design.md#4-definitions) defines the band per channel over the learned set: `center` = median, `spread` = 1.4826 × MAD, and `lo`/`hi` = numpy `linear` quantiles at 1 − q and q, with q between 0.9 and 0.999. The set is the last `horizon` accepted values. The horizon runs from 60 s to 24 h; in fixed mode it is the learning time. The design already allows a histogram with "fixed, documented bins with at most 0.5 % relative error" if `events.py` uses the same bins.

Stage A stores 9 × 86,400 float32 values in PSRAM (`learned_ring`, 3.1 MB) plus `band_scratch` (337 KiB). Every 10 learned windows the band task copies up to 86,400 values per channel and selects four quantiles with `nth_element`.

The **spread is the hard part**. On the quiet bench the window values vary very little:

| Channel (v2a-quiet-70min, X axis) | center | spread | spread / center |
| --- | --- | --- | --- |
| RMS | 0.0494 m/s² | 0.00036 m/s² | 0.72 % |
| peak | 0.198 m/s² | 0.0137 m/s² | 6.9 % |
| kurtosis | 3.006 | 0.049 | 1.6 % |

A structure with 0.1 % relative resolution therefore resolves the RMS spread in only about 7 steps. The MAD is the median of `|x − center|`, so any rounding of x and of the center goes straight into it.

## Candidates

All candidates define the learned set as a list of float32 values. The firmware and `events.py` can rebuild that list from integer state (counts, ranks, bin numbers) with the same float32 arithmetic. The band is then `events.band_stats` of that list, the same function as today. For speed, the firmware may select from the compact state directly without building the list (see the [firmware implementation](#firmware-and-replay)).

| Candidate | How it stores a value | Expiry |
| --- | --- | --- |
| float32 ring (stage A) | 4 bytes, exact | exact |
| fp16 ring | 2 bytes, IEEE half (numpy `float16`) | exact |
| Log bins with an index ring | 2-byte bin number in a ring plus a count per bin | exact |
| Log-bin blocks | sparse (bin, count) list per block of 600 values | whole blocks, the oldest thinned |
| Rank blocks | K order statistics per block, linear in rank between them | whole blocks, the oldest thinned |
| **Hybrid** | newest 3,600 values exact, older hours as sparse log-bin lists | exact up to 1 h, then whole hours, the oldest thinned |

**Log bins.** A positive float32 is 1.m × 2^e. Shifting its bits right by `23 − b` keeps the exponent and the top `b` mantissa bits. That gives 2^b bins per octave, each at most 2^−b of its lower edge wide. The index needs no `log()`, is identical in C and NumPy, covers the whole float range and fits in 16 bits for `b ≤ 8`. With `b = 8` a bin is at most 0.39 % wide, so every quantile is within 0.39 % of the exact one. That is inside the design's 0.5 % limit. This is the mapping of a DDSketch with relative accuracy 0.2 %. The same mapping with `b = 10` would be fp16's own resolution.

**Values inside a bin.** A bin with n values stands for the values `lower + width × (2j + 1) / 2n`, j = 0 … n − 1, spread evenly over the bin. Putting all n values at the bin middle instead makes the MAD jump in whole bin widths: the spread was then up to 34 % off. Spreading the values brings that down to 4 %. Because the k-th value has a closed form, the firmware can select it without building the list (`kth_from_bins`, tested against the full list).

**Thinning the oldest block.** If the horizon ends inside a summarised block, the set takes `needed` of its values at ranks `(2i + 1) × n / (2 × needed)` (integer arithmetic). The set then holds exactly `horizon` values, as today, so `set_size` in the band group does not change.

**Rank blocks.** Every block of B values is sorted and K order statistics are kept at fixed ranks. The ranks follow a Chebyshev spacing, dense in both tails where `lo` and `hi` live, for example `0, 2, 6, 14, …, 585, 593, 597, 599` for K = 32 and B = 600. Values are linear in rank between them. These blocks are bounded and data-independent, but see the results.

## Method

- **Data.** Real window values come from `v2a-quiet-70min.xyz` (4,216 windows) and `prov-quiet-default-120min.xyz` (7,228 windows), read with the STATS decoder of `window_stats.py`. The provisional recording carries an EVENT kind that the stage A parser rejects, so a lenient session skips those frames. The recordings stay in `docs/lokal/aufnahmen`.
- **Synthetic 24 h series** (86,400 windows, built from 10 min chunks of the quiet recordings in random order):
  - tiled quiet
  - slow drift: RMS and peak +30 % over the day
  - step: RMS and peak +50 % at 12 h
  - bimodal: idle and running (RMS and peak × 3, kurtosis + 0.3) in stretches of 20 to 60 min
  - heavy tails: 2 % of the windows replaced by impact windows from `stage3-tap-20261204.xyz`. That recording only has 14 such windows, so the same values recur
  - tiny energies: x² / 1000, about 10⁻⁶, like the planned frequency-band energies
- **Replay.** Each channel is replayed on its own. Every 60 windows (real data) or 900 windows (synthetic data), each candidate computes its band from the same learned set, and the following windows are judged with it. On the real recordings, values are admitted by the stage A rules with the exact band: all values while learning (10 min), then only values inside the end lines. In the synthetic series every value is learned, as if stage B adoption had taken each change. Horizons are 1 h and "everything" on the real data and 24 h on the synthetic data. k = 3, and q = 0.99 unless stated otherwise.
- **Errors** are measured against float64 (`np.median`, `np.quantile`) over the exact set. The maximum is taken over all channels, checks and cases; the typical value is the largest per-case median.
- **Decisions** are compared with stage A (float32 exact selection): trigger (`value > on`) and drop (`value < drop`). This is done twice:
  - with the default floors (0.1, 0.5, 6.0)
  - with all floors at 0, so that only the band decides
  
  On the quiet bench the floors dominate: the RMS floor of 0.1 m/s² lies far above the learned band. The zero-floor count is the stricter test.
- **CPU** is estimated from element operations per recompute, at 20 cycles per operation on PSRAM data and 240 MHz. It is **not measured**. The ratios between candidates matter more than the absolute numbers.

## Results

q = 0.99, all cases (4,655,592 judged windows per candidate). Memory is the allocation per channel for a 24 h horizon; for stage A it includes a ninth of the shared scratch buffer.

| Candidate | KiB per channel | Recompute, 9 ch (est.) | center max / typ | spread max / typ | lo max / typ | hi max / typ | max shift of trigger / drop line | changed decisions, floors | changed decisions, band only |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| float32 ring (stage A) | 375 | ~650 ms | 6e-6 % / 0 | 0.001 % / 0 | 6e-6 % / 0 | 6e-6 % / 0 | 0 / 0 spreads | 0 | 0 |
| fp16 ring | 188 | ~710 ms | 1.5 % / 0.03 % | 207 % / 1.4 % | 1.5 % / 0.05 % | 1.2 % / 0.03 % | 6.5 / 7.2 | 8 | 7,722 |
| log bins 2^8, index ring, middle | 185 | ~50 ms | 0.19 % / 0.11 % | 34 % / 6.0 % | 0.19 % / 0.08 % | 0.19 % / 0.09 % | 1.2 / 1.2 | 29 | 287 |
| log bins 2^8, index ring, spread | 185 | ~50 ms | 0.23 % / 0.01 % | 4.3 % / 0.55 % | 0.20 % / 0.02 % | 0.30 % / 0.05 % | 0.84 / 0.22 | 10 | 67 |
| log bins 2^7, index ring, spread | 177 | ~40 ms | 0.25 % / 0.03 % | 12 % / 1.2 % | 0.27 % / 0.06 % | 0.58 % / 0.13 % | 2.8 / 0.62 | 28 | 289 |
| log-bin blocks 2^8, 600 values | 355 bound (130 used) | ~50 ms | 0.14 % / 0.01 % | 4.7 % / 0.59 % | 0.30 % / 0.03 % | 0.75 % / 0.07 % | 0.78 / 0.23 | 9 | 51 |
| rank blocks 32 of 600, raw 3,600 | 31 | ~170 ms | **108 %** / 0.11 % | **2,180 %** / 0.89 % | 0.30 % / 0.02 % | **149 %** / 3.9 % | 180 / 65 | 260 | 565 |
| rank blocks 64 of 1,200, raw 1,200 | 23 | ~95 ms | 94 % / 0.07 % | 2,050 % / 0.66 % | 0.49 % / 0.02 % | 47 % / 1.9 % | 129 / 62 | 152 | 462 |
| rank blocks 16 of 600, raw 600 | 11 | ~120 ms | 96 % / 0.37 % | 2,150 % / 3.9 % | 0.89 % / 0.20 % | 1,130 % / 442 % | 734 / 65 | 2,043 | 3,394 |
| **hybrid 2^8, raw 3,600, hourly blocks, cap 320** | **44** | **~100 ms** | 0.14 % / 0.01 % | 3.8 % / 0.26 % | 0.15 % / 0.01 % | 0.27 % / 0.04 % | 0.83 / 0.17 | **10** | **67** |
| hybrid 2^7, cap 192 | 32 | ~85 ms | 0.26 % / 0.03 % | 12 % / 0.80 % | 0.23 % / 0.04 % | 0.54 % / 0.11 % | 2.6 / 0.54 | 22 | 255 |

Error in spreads of the exact band (largest over all cases): hybrid 2^8: center 0.02, lo 0.09, hi 0.82. fp16: center 1.03, lo 0.95, hi 0.81.

### Per case, hybrid 2^8 against fp16

| Case | Hybrid: spread max | Hybrid: band-only changes | fp16: spread max | fp16: band-only changes |
| --- | --- | --- | --- | --- |
| Real, horizon 1 h | 0 (exact) | 0 | 10 % | 0 |
| Real, horizon all | 2.8 % | 0 | 10 % | 0 |
| tiled quiet | 3.3 % | 5 | 7.3 % | 16 |
| slow drift | 1.3 % | 2 | 5.0 % | 4 |
| step +50 % | 3.3 % | 34 | 7.9 % | 46 |
| bimodal | 3.8 % | 1 | 4.6 % | 1 |
| heavy tails | 3.2 % | 19 | 9.7 % | 0 |
| tiny energies | 2.1 % | 6 | 207 % | 7,655 |

The changed decisions cluster in the step series, right after the step, where many windows sit just at a line, and in the heavy-tail series, where the same 14 impact values recur close to the trigger line. A changed decision means the value lay within a fraction of a spread of the line under both bands.

### Other quantiles

With q = 0.9, the hybrid is better: `hi` is at most 0.06 % off and 7 decisions change with the floors. With q = 0.999 on the heavy-tail series, `hi` sits among the impact values, for example a kurtosis of 100. A 0.2 % bin error there is about 8 spreads of the quiet body. 383 of 745,200 windows changed with the floors, all of them impact values within 0.25 % of the trigger line. They recur because the series repeats only 14 distinct impact windows. Stage A has the same sensitivity to the next impact value. Relative to the threshold, the change stays below the design's 0.5 %.

### Why the rank sketches fail

A rank sketch keeps the rank error small, about 1/K of a block. But it fills the ranks between two kept order statistics with values on a straight line. If a block contains a state change, or 12 impacts among 588 quiet windows, that line runs through a value range where no window ever was. The center of the bimodal series and the `hi` of the impact series then land in that invented range. Log bins only ever put a value into the bin where a real value was, so their error stays below one bin width.

### Why fp16 is worse than its 0.05 % suggests

fp16 has 1,024 steps per octave, finer than 2^8 bins. But all values of a step collapse onto one number. The MAD then picks from a coarse grid of deviations: at 0.065 m/s² one step is 6·10⁻⁵ m/s², and the spread is 4.7·10⁻⁴. Log bins with evenly spread values avoid that, which is why 2^8 bins beat fp16 on the spread. Below 2^−14 ≈ 6·10⁻⁵ fp16 loses precision (subnormals), and below 6·10⁻⁸ every value becomes 0. RMS in m/s² is safe, but band energies in (m/s²)² are not.

## Recommendation

Use the **hybrid** with these parameters:

| Parameter | Value |
| --- | --- |
| Raw ring | 3,600 float32 values per channel (14.1 KiB), exact |
| Block | 3,600 learned values (1 h at one value per window) |
| Bin | `bits(x) >> 15` of the float32 value: 256 bins per octave, ≤ 0.39 % wide. Values ≤ 0 go to bin 0. NaN is never learned |
| Block list | up to 320 entries of (uint16 bin, uint16 count), 1.25 KiB per block. The largest block seen held 306 entries, and no block had to be coarsened. A block with more bins drops one sub-bin bit (`bin >> 1`) until it fits and stores that shift |
| Blocks | 24 per channel for 24 h (30 KiB) |
| Values in a bin | `lower + width × (2j + 1) / 2n` in float32 |
| Oldest block | thinned to ranks `(2i + 1) × n / (2 × needed)` |

- **Memory:** 44.1 KiB per channel for 24 h, 397 KiB for 9 channels, against 3.3 MiB today, scratch included. This frees about 3 MB of PSRAM for Wi-Fi and replay buffers.
- **New channels:** 12 frequency-band energies cost another 530 KiB. They need no new bin layout, because the float bit mapping covers every magnitude.
- **Shared scratch:** 14 KiB for sorting the raw hour plus 30 KiB for merging the block lists, used one channel at a time.
- **CPU (estimate, every 10 learned windows, 9 channels):**
  - Horizon ≤ 1 h: about 30 ms, the stage A path on 3,600 values.
  - 24 h: about 100 ms, against about 650 ms today. That is roughly 1 % of core 0 instead of 6.5 %.
  - Per window: one store and one shift.
  - Per hour and channel: one sort of 3,600 values.
- **Accuracy:**
  - **Up to a 1 h horizon:** exactly stage A.
  - **Beyond:** center, lo and hi within 0.3 %, typically 0.01 % to 0.04 %. The spread is within 4 %, typically 0.3 %. Decisions changed in about 2 of a million windows with the floors, and 14 of a million with zero floors.

The plain log-bin index ring (185 KiB) is as accurate and exact at the horizon edge. Keep it as the fallback if exact expiry beyond 1 h turns out to matter. The 2^7 variants save little memory and triple the changed decisions.

### Firmware and replay

The capture task appends to the exact ring and accumulates the histogram as values arrive. Completed blocks are immutable until their slots are reused. The band task copies the requested state in bounded chunks and computes the quantiles from ranks in the raw values and histograms. It counts distances on either side of the center for the MAD. It never expands the full 24 h set. A band header state bit identifies the hybrid algorithm so `events.py` selects the matching model. Older recordings retain the exact replay. The saved band format is unchanged.

Two details differ from the prototype:

- **Snapshot margin.** The band task runs at low priority and copies one channel after the other while the capture task keeps learning. The exact ring therefore holds 3,600 + 600 slots per channel (`snapshot_margin`, 600 values or 10 min). If the copy of a channel is delayed by more than 600 new values, the writer may have reused slots, so the band task discards the job and requests it again. The extra slots add about 21 KiB for nine channels: about 441 KiB for the histories plus 44 KiB shared scratch, **about 485 KiB** in total.
- **Tiny values.** A bin whose lower edge lies below the smallest normal float32 (bit pattern below `0x00800000`) expands to exactly 0, both in the firmware and in [`learned_set.py`](../../scripts/learned_set.py). The result therefore does not depend on how the FPU handles subnormal numbers.

## Risks and open questions

- **Synthetic 24 h data.** The drift, step, two-state and impact patterns are plausible but invented. Record a real 24 h run, evenings or a weekend as usual, and repeat the comparison: `--recordings` with the new file.
- **The horizon edge beyond 1 h** is approximate. The oldest hour is thinned evenly, not by arrival time. A distribution that changes within that hour moves the band slightly. The effect is included in the numbers above.
- **Uneven bins.** The bin layout assumes the values are evenly spread within a bin. A channel with very few distinct values, such as a quantised or saturated value, would make the MAD differ from stage A by up to one bin width.
- **Coarsening never happened** in the data here (maximum 306 of 320 entries). A machine with a very wide value range in one hour would lose one sub-bin bit for that hour, doubling its error to 0.78 %.
- **The CPU numbers are estimates.** The firmware with the compact set was [measured on 2027-01-02](../firmware/datenpfad-und-verarbeitung.md#band-from-24-h): about 0.6 s for a band from 24 h, six times the estimate above. That includes the quantiles of impact rule B, which the estimate did not know. A faster search brought it to [about 0.2 s](../firmware/datenpfad-und-verarbeitung.md#band-from-24-h-wifi) the same day. The old one was not measured.
- **q = 0.999 with impacts in the learned set** puts `hi` in a sparse tail. There a 0.2 % bin error is several spreads of the quiet body, which is acceptable relative to the threshold. Revisit this if the impact rhythm mode or stage B adoption learns impacts deliberately.
- **Pending buffers (stage B)** are short (10 min) and can stay as float32.
