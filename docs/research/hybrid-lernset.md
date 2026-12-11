# The hybrid learned set, explained with pictures

For each of X, Y and Z, the ESP32-S3 learns three features from every one-second window. The learned set holds the accepted feature values. The high-rate raw data for events lives in a separate buffer.

![A schematic acceleration signal and the features computed from it: RMS, peak and kurtosis.](../assets/hybrid-merkmale.svg)

## Exact ring and hour blocks

For each channel, the microcontroller keeps the newest 3,600 accepted values as float32. A learning horizon of up to 3,600 values reads directly from this ring. A longer horizon adds histograms of the older blocks. Up to 86,400 accepted values per channel go into the statistics. If a channel skips values during an event, a block can last longer than one clock hour.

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

`center` is the median. `spread` is the median absolute deviation from the median, scaled by 1.4826. `lo` and `hi` bound the normal range, by default at 1 % and 99 %. The upper trigger threshold is `max(hi + k × spread, floor)`.

![Distribution of the learned values with lo, median, hi and the upper trigger line.](../assets/hybrid-lernverteilung.svg)

## Memory and replay results

The old float32 ring needed almost 3 MiB without scratch. For nine channels the hybrid firmware needs about 441 KiB for the histories, including the 600 spare slots, plus 44 KiB of shared scratch for the evaluation: about 485 KiB in total. That leaves room for more features, such as the twelve proposed frequency-band energies. The run time on the board still has to be measured. The figure below shows the research layout without the 600 spare slots, so its 0.41 MiB is about 21 KiB lower than the firmware.

![Largest spread deviation in the replay, and the computed history memory for nine and 21 channels.](../assets/hybrid-vergleich.svg)

With `q = 0.99`, 10 of 4,655,592 decisions changed with the default minimum thresholds. With the minimum thresholds set to zero, 67 changed. The long series in the replay were built synthetically from shorter recordings.

The figures follow examples from an external discussion. Parameters, tests and limits are in the [research report](compact-learned-set.md).
