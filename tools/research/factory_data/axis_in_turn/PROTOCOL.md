# Protocol: one axis per cycle instead of all three

Written on 2026-12-25, before the run. The verdicts of the single measurements are known from the [factory data study](../PROTOCOL.md) and are not computed again. No diagnosis rule changes, only the question which measurements exist.

## Question

Diagnosing one axis per cycle in turn saves energy ([what is left to save](../../../../docs/firmware/interval-energy-explained.md#what-is-left-to-save)). How much later does the vote report a damage, and do false alarms change?

## Schedules

The vote is that of the firmware: a part counts when 3 of the last 5 valid measurements of the same axis name it. Alarm parts are the outer and the inner race.

| Name | Axis of the next cycle |
| --- | --- |
| `every` | all three axes, as today |
| `turn` | x, y, z, x, … |
| `focus` | as `turn`. When the axis just measured names a race and has no voted alarm, it is measured again in the next cycles, until it has a voted alarm, or its last two valid measurements were quiet, or 4 repeats are used. Then the turn goes on with the next axis. A rejected measurement uses up a repeat |

`focus` costs the same energy as `turn`: one axis per cycle.

## Part 1: recorded sequences

Tables `results/node_records.csv` (cases 4, 5, 11) and `results/lower_records.csv` (the others), run `primary`, rule `planned`, every row in time order, one row as one cycle. A bearing has one recorded axis. The other two axes are taken as quiet, and each schedule is run with the recorded axis at each of the three places of the turn.

- **Damage found:** the damaged part has a voted alarm in at least half of the valid labelled measurements that the schedule made.
- **Delay:** first cycle of the lasting alarm (at least half of all later valid measurements of the schedule have it too), minus the same for `every`.
- **False episodes:** changes of the voted race alarm from off to on in the main healthy set (`train` files and both bearings of case 11). Machine 2/9 is counted separately, because its alarms come from a wrong speed and from an early real damage.

## Part 2: computed sequences

Every measurement names the damaged race with probability p, independently. p = 1, 0.9, 0.7, 0.5; 20,000 runs each. Delay in cycles from the start of the damage to the voted alarm. False alarms: all three axes name a wrong race with probability q = 0.01, 0.03, 0.10 per measurement, 1,000,000 cycles. Independence is an assumption; real errors come in groups, which part 1 shows.

## Passed when

1. `turn` finds every damage that `every` finds, at all three places.
2. `turn` has no more false episodes than `every`, at all three places.
3. `focus` replaces `turn` as the proposal only if it passes 1 and 2 as well and its mean delay is at most half of that of `turn` in part 2 at p = 0.9 and 0.7.

A failed criterion is reported as failed.

## Log

- 2026-12-25: protocol written, then one run. Criterion 1 failed for both schedules (case 9 at every place, case 4 at one), criterion 2 passed, criterion 3 failed (0.45 of the delay at p = 0.9, 0.51 at 0.7).
- 2026-12-25, after an independent review with its own code, which reproduced the tables of part 1 and the mean delays of part 2:
  - **Choices the text above left open:** in part 2 only one of the three axes names the damage, and the delay is the number of cycles before the one with the alarm (an alarm in the first cycle counts 0). If all three axes name it, the ratios are 0.37 and 0.48 and criterion 3 alone would pass. Counted from 1, the ratio at p = 0.9 is 0.512 and fails too. The proposal is not replaced in any reading, because criterion 1 fails.
  - **Criterion 2 is weak:** the main set has no false episode under any schedule.
  - `summary.json` now has the combined verdict. No number changed.
