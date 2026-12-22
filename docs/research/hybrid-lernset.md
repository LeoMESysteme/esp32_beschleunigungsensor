# The hybrid learned set, explained with pictures

[Project overview](../../README.md) · [Event detection](../firmware/ereigniserkennung.md) · [How fault detection works](../fault-detection.md) · [Research report](compact-learned-set.md) · [Interactive figures](hybrid-lernset.html)

**Status, 2026-12-22: in the firmware on `main`** ([source](../../main/monitor_learned_set.hpp)).

To know what is normal, the node remembers up to 24 hours of values. This page shows how it does that in 485 KiB instead of 3.3 MiB, scratch memory included, and what the shortcut costs in accuracy.

**The idea:** the newest hour is kept exactly. Every older hour is reduced to a table that says how often each value occurred. The band computed from both differs very little from the exact one: 10 of 4.7 million decisions changed in the replay.

For each of X, Y and Z, the node learns three features from every one-second window ([what they mean](../firmware/ereigniserkennung.md#1-the-nine-channels)). The learned set holds the accepted feature values. The high-rate raw data for events lives in a separate buffer.

![A schematic acceleration signal and the features computed from it: RMS, peak and kurtosis.](../assets/hybrid-merkmale.svg)

## Exact ring and hour blocks

For each channel, the microcontroller keeps the newest 3,600 accepted values as float32. A learning horizon of up to 3,600 values reads directly from this ring. With a longer horizon only the current, unfinished block is read exactly; all finished blocks come from their histograms. Up to 86,400 accepted values per channel go into the statistics. If a channel skips values during an event, a block can last longer than one clock hour.

The ring has 600 spare slots per channel (`snapshot_margin`, 10 min). The band task runs at low priority and copies one channel at a time while new values keep arriving. If a copy is delayed by more than those 600 values, the task discards it and tries again, so it never mixes old and new values.

In the lower half of the figure, a horizon of 90 minutes reaches back to 11:15 if every value was accepted. The 45 minutes since 12:00 supply 2,700 exact values. For the oldest block, the ESP picks 2,700 stand-in values spread evenly over the sorted ranks. The total count is exact. Which part of the hour these values came from is only approximated.

![Exact ring and hour blocks. The 90-minute horizon combines 2,700 approximated and 2,700 exact values.](../assets/hybrid-horizont.svg)

## Logarithmic bins

A histogram stores, for every occupied value range (a **bin**), its number and how many values fell into it. The example gives the pairs (1, 1), (2, 4), (3, 7), (4, 3) and (5, 1). One bin entry takes four bytes. The 320 possible entries of a block need at most 1,280 bytes plus some block metadata. The 3,600 float32 values of the same block need 14,400 bytes.

![Sixteen example RMS values in five bins, and the matching counts.](../assets/hybrid-histogramm.svg)

Every doubling of the value has 256 bins. The firmware gets the bin number by shifting the float32 bits right by 15 places. For positive normal values a bin is at most 0.39 % of its lower edge wide. If more than 320 bins are occupied, neighbouring bins are merged into coarser ones.

Bins below the smallest normal float32 (bit pattern below `0x00800000`) expand to exactly 0, in the firmware and in [`learned_set.py`](../../scripts/learned_set.py). The result then does not depend on how the FPU handles subnormal numbers.

For four values in one bin, the hybrid evaluation uses four evenly spaced stand-in values. This approximates the spread better than putting all four values in the middle of the bin.

[Interactive figures on bin width, stand-in values and learning progress](hybrid-lernset.html). Open the HTML file locally in a browser.

## From the learned set to the trigger line

`center` is the median. `spread` is the median absolute deviation from the median, scaled by 1.4826. `lo` and `hi` bound the normal range, by default at 1 % and 99 %. The upper trigger threshold is `max(hi + k × spread, floor)` ([all lines](../firmware/ereigniserkennung.md#3-the-band-and-its-thresholds)).

![Histogram of 3,600 simulated RMS values in 17 bins, with lo 0.0497, center 0.0503, hi 0.0509 and the trigger at 0.0517 m/s², three spreads above hi.](../assets/hybrid-lernverteilung.svg)

*Simulated hour of a quiet sensor, computed with the bins and band functions of the replay ([generator](../../scripts/generate_learned_set_diagrams.py)). The minimum threshold is left out; at 0.1 m/s² it would replace this trigger.*

## Memory and replay results

The figure compares the hybrid with the alternatives that were tested.

The old float32 ring needed 3.3 MiB: 2.97 MiB for the values and 0.33 MiB of scratch. For nine channels the hybrid firmware needs about 441 KiB for the histories, including the 600 spare slots, plus 44 KiB of shared scratch for the evaluation: about 485 KiB in total. That leaves room for more features, such as the twelve proposed frequency-band energies. The run time on the board still has to be measured.

![Largest spread deviation in the replay, and the computed history memory for nine and 21 channels.](../assets/hybrid-vergleich.svg)

With `q = 0.99`, 10 of 4,655,592 decisions changed with the default minimum thresholds. With the minimum thresholds set to zero, 67 changed. The long series in that replay were built from shorter recordings. Later, a bench run of 20 h with a horizon of 24 h used the hour blocks on the real node: device and replay agreed in all 72,474 windows ([log](fault-detection-visualization-brief.md#3-current-limits-and-bench-results)).

**Not checked yet:** the computing time on the board, and a horizon of 24 h that is completely full.

Parameters, tests and limits are in the [research report](compact-learned-set.md).
