# Protocol: the planned health limits for peak and kurtosis

Written on 2026-12-28, before the first run. It follows the [fixed-reference study](../level_reference/PROTOCOL.md), which looked at the RMS only. PC study, the firmware does not change.

## Question

The [design](../../../docs/firmware/baseline-v2-design.md#6-reference-and-health) plans a warning and an alarm when the center of a channel reaches a multiple of its fixed reference: RMS and peak at 2.0 and 4.0, kurtosis at 1.5 and 2.5. No data stands behind the limits for peak and kurtosis. How many new and how many damaged bearings pass them, and do they show damage that the RMS misses?

## Rule, unchanged

- Values as in the firmware: RMS, peak (largest distance from the mean) and kurtosis (Gaussian noise: 3) of 1 s without its mean.
- **Pulp mill:** the value of a record is the median over its full seconds. Records are 1.28 to 25.6 s long, so a second is always there.
- **Rigs:** the whole record is one window (IMS 0.92 s, XJTU-SY 1.18 s, at 10 kHz).
- Reference: median of the first 10 records. Center: median of the last 10. Notice: center / reference beyond the limit in 3 checks in a row, rises only. The highest axis counts.
- Selection of the records and names of the groups as in `level_reference`: speed within ±5 %; 17 new bearings, 15 other ones labelled healthy, 10 damaged; 27 rig bearings, 19 of them with a documented fault.

No other rule and no search for a best limit. The neighbouring limits 1.3, 1.5, 2.0, 2.5 and 4.0 are reported for all three values, but nothing is chosen from them.

## Criteria, for peak at 2.0 and kurtosis at 1.5 separately

1. **Quiet in the mill:** a notice on at most 1 of the 17 new bearings, and on at most 2 of the 9 machines among all bearings labelled healthy.
2. **Adds something in the mill:** a notice on at least 1 damaged bearing that the RMS at 2.0 does not show, and on no more bearings labelled healthy that the RMS does not show than such damaged ones. Cases 1 and 4, which never got louder than 1.2, are named separately.
3. **Quiet on the rigs:** a notice in the first third of life on at most 2 of the 27 bearings.
4. **Finds on the rigs:** a notice before the end on at least 90 % of the 19 bearings with a documented fault.

A limit is **supported** when 1, 3 and 4 hold, and **useful beside the RMS** when 2 holds. Passing says little with so few bearings; failing is the stronger result.

## Known before

- **All data was used before.** Mill and rigs served the fixed-reference study with the RMS, the mill also the diagnosis and scatter studies. The RMS results at 2.0 are known: 1 of 17 new, 4 of 15 other healthy (3 of 9 machines together), 4 of 10 damaged; rigs 1 early, 18 of 19 found. Peak and kurtosis were not looked at with these limits.
- Expected: kurtosis falls again when the impacts of a growing damage overlap. The rule keeps a notice once given, so this costs nothing here, but a node would show the level going back.
- Expected: a signal of tones has a kurtosis near 1.5. It reaches 1.5 times its reference when it merely becomes noisier. The reference kurtosis of each notice is therefore reported.
- The mill sensors sample at 512 Hz to 12.8 kHz, and the seconds of slow machines hold 1.5 turns. Peak and kurtosis depend on both, so the figures do not carry over to the node one to one.

## Log

- 2026-12-28: protocol written and committed. Only record lengths, rates and labels had been looked at for it.
- 2026-12-28, first run (`limits.py`): peak **failed** criterion 1 (2 new bearings, 3 machines) and passed 2, 3 and 4. Kurtosis passed 1, 2 and 3 and **failed** criterion 4 (10 of 19).
- `limits.py` ran a second time to add the columns below. All other columns and `summary.json` were compared with the first run and are identical.
- Added after the run: the columns `*_lasting` (highest ratio kept for 3 checks) for the figure, and `afterwards.py` for questions that came up while reading the tables: both limits together, a lower RMS limit instead, the lead over the RMS, and whether the kurtosis falls back. None of it is part of a criterion.
- 2026-12-28, independent review with its own code: all notices, ratios and counts were reproduced from the raw data. Corrected after it, in the text only:
  - The page had called kurtosis without early warning. Compared with the RMS it was 14 and 11 % of the life earlier on two IMS bearings, though not earlier than the peak.
  - The RMS fails criterion 1 as well (3 machines). The page now says so, and its recommendation changed from "RMS alone" to "RMS and peak".
  - The verdict "useful beside the RMS" was missing, and overlapping impacts had been given as a proven cause.
