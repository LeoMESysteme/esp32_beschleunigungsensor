# Protocol: a load-cycle model that follows the phase

Written on 2026-12-27, before the first run. It answers the item "Rethink the load-cycle model" of the [TODO](../../../TODO.md). PC study only: neither the firmware nor the simulator changes.

## Question

The model in the simulator freezes period and phase after learning. Can a model that follows the phase and freezes only the course, the level and the widths tell a real change from ordinary timing scatter, without false notices over a day?

## Models

| Name | What it is |
| --- | --- |
| `flat` | One band per channel as in the firmware: quantiles 1 and 99 %, `k` = 3 window spreads, continuous learning over 1 h. Recomputed every 600 instead of 10 windows, no floors |
| `frozen` | The model of `tools/xyz-live.html`: a sine with the period and phase of the learning time, `k` = 3 |
| `tracked` | New, below |

`tracked` works on the 1 s RMS values of one channel:

1. **Bounded memory:** at most 4,096 values, averaged over 2, 3, … s for longer learning times.
2. **Period** from the autocorrelation (two FFTs), between 16 s and a quarter of the learning time. One lag of a period tolerates a wandering period; a spectrum over the whole learning time smears.
3. **Course:** 32 phase bins (16 below 64 s), learned from cycles that were aligned first.
4. **Following:** four times per cycle the last cycle is folded and compared with the course at all shifts. The shift corrects phase and period. This is always on.
5. **Frozen:** course, level, scatter of the folds, scatter of the shifts.
6. **Output: slow notices only, never an event.** *Timing* when the shift summed over two cycles leaves the learned scatter, *level* when at least a quarter of the bins leaves the course for a full cycle after alignment, *lost* when the last two cycles no longer resemble the course. The flat band stays responsible for fast events.
7. **Refusal:** without a clear cycle the model stays off. If the learned timing scatter is too large to see a shift of 0.2 cycles, only the timing notice stays off.

## Data

**Computed series** of 1 s RMS values: course sine (±8 %), on/off (40 % of the time loaded, idle at 30 %) or three steps; mean period 47, 180 or 600 s; every cycle's period scatters by 0, 1 or 3 % (independent), plus a slow wander of ±1 % over 6 h; level wander ±3 % over 9 h; window scatter 2 % with a correlation of 0.5 between neighbours. All of these figures are **assumed**. Learning takes 1 h or 12 periods, whichever is longer, then 24 h follow.

**Irregular series:** period scatter 25 %; an on/off course with exponentially distributed pauses; no cycle, only correlated scatter; a slow random wander without a period.

**Recorded machine**, if the download is approved: motor current of a compressor on a train (MetroPT-3, UCI 791). It is no vibration, but its cycle times and pauses are real. One run with the frozen parameters, no tuning on it.

Parameters are chosen on seeds below 1000. The final run uses seeds from 5000, once.

## Passed when (final run, `tracked`)

1. **Quiet when healthy:** at most 0.1 notices per day over all regular healthy runs, and no combination of course, period and scatter above 1 per day.
2. **Timing:** a lasting jump of a quarter cycle gives a timing notice within 4 cycles in at least 95 % of the runs with 0 or 1 % period scatter. For 3 % the result is only reported.
3. **Level:** a lasting rise by 20 % gives a level notice within 6 cycles in at least 95 % of all regular runs.
4. **Accepts:** the model switches on in at least 95 % of the regular runs.
5. **Irregular machines:** the model refuses, or gives at most 0.1 notices per day, for each irregular kind.
6. **Recorded machine:** as 5, on the stretches outside the reported failures.

A failed criterion is reported as failed.

## Log

- 2026-12-27: protocol written.
- 2026-12-27, development on seeds 0 to 11, before the final run. Changed after false level notices on short on/off cycles: level limits per bin instead of one for all, steep bins not counted, the 10 % floor taken from the course instead of its mean. Changed after false timing notices at 3 % scatter: timing notice off above a limit of 0.17 instead of 0.20 cycles, refusal above a learned scatter of 0.06 cycles, wider limit after few learned cycles.
- 2026-12-27, final run, seeds 5000 to 5019, `load_cycle.py` with SHA-256 `22ebf16f…e0f1`: criteria 1 to 5 passed.
- 2026-12-27, recorded machine: the download was approved by two independent reviewers. Only the time steps and gaps were looked at (rows mostly every 10 s, 331 gaps over 60 s), no current values. Fixed before the run:
  - Current put on a 10 s grid by linear interpolation; one grid step takes the place of 1 s. The shortest period is then 160 s.
  - A gap over 60 s ends a stretch. Each stretch gives blocks of 10 h learning and up to 24 h watching, at least 2 h. A block that touches a reported failure (18 April; 29 May 23:30 to 30 May 06:00; 5 June 10:00 to 7 June 14:30; 15 July 14:30 to 19:00, all 2020) is left out.
  - Reported: share of blocks with a cycle, notices per watched day, the same for the flat band. One run.
- 2026-12-27, recorded machine: criterion 6 **failed**, 17 notices in 85.5 days (0.20 per day), all in the 15 accepted of 153 blocks.
- 2026-12-27, independent review with its own code: all figures of `summary.json` and `recorded.json` reproduced, no look-ahead found, the frozen model confirmed against the JavaScript of the page (7 of 8 series equal, the eighth 339 against 324 events). It found that the irregular test at 25 % scatter was too easy, that lasting deviations count only once, and that several sentences claimed too much. `probe.py` was added for that. The generator got parameters for it (new SHA-256 `c4713f92…02a8`); 9 of the 540 runs were repeated with equal results.
- 2026-12-27: the data description names maintenance on 8 June 2020 at 16:00, inside the learning time of one accepted block (5 notices). Without it 0.14 per day, still failed.
