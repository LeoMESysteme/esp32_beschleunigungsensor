# Protocol: a fixed reference per operating state for slow rises

Written on 2026-12-28, before the first run. It follows the [state-band study](../state_bands/PROTOCOL.md): its bands learn along, so a level that rises by 20 % over 6 h or more is learned and not reported. PC study only, the firmware does not change.

## Question

The [design](../../../docs/firmware/baseline-v2-design.md#6-reference-and-health) compares the center of a channel with a fixed reference and warns at a ratio of 2.0. With one reference per operating state the comparison is fairer. Can the limit then be so tight that a slow rise by 20 % is found, or does the level of a healthy machine drift as far by itself?

## Rule

1. Learn the levels as in `state_bands.learn`. The median of each level is its **reference** and never changes.
2. The bands go on learning as before. The median of the last 3,600 windows of a level is its **center**. The band that follows says which level a window belongs to.
3. Every 600 windows: ratio = center / reference, per level. A level below 3 % of the 99 % quantile (machine off) has no meaningful ratio and is left out.
4. **Notice** when the ratio of the same level lies outside 1/limit to limit in 3 checks in a row.

The limit under test is **1.15**, because the sought rise is 1.2. Other limits (1.1, 1.2, 1.3, 1.5, 2.0) are reported.

For comparison `single`: one reference and one center for all windows, as in the design.

## Data

- **Computed machines** of the state-band study: on/off with pauses on demand (0.3 and 1.0), compressor-like (0.1, 0.6, 1.0), steps with a period of 600 s and 5 % scatter (0.6, 1.0, 1.3). Learning 12 mean periods, at least 1 h. Scatter 2 and 4 %, the second because of the [measured values](../../../docs/research/value-scatter.md). Wander ±3 % over 9 h. One level rises by 20 % over 24 h or over 7 days, beginning 6 h after learning, and stays. Seeds 0 to 9.
- **Compressor** (motor current, MetroPT-3): all blocks of the load-cycle study without the documented failures, joined in order of time, February to August 2020. References are learned every 7 days on 10 h and then followed to the end. This recording was already used in two studies. It is no vibration.
- **Pulp mill** (SCA): RMS of the healthy records (label 0, speed within ±5 % of the median), reference: median of the first 10, center: median of the last 10. Whole files, one to 16 months. No operating states are known there.
- **Damaged bearings** of the pulp mill, the same over the whole `test` file, to see how far the RMS rises before the bearing is changed. Reported only.

## Passed when

1. **Finds, computed:** the slow rise by 20 % is found before 24 h after its end in at least 90 % of the runs, at 2 and at 4 % scatter, and a run without a change gives a notice in at most 5 %.
2. **Quiet, compressor:** the ratio of the idle and of the loaded level lies outside 1/1.15 to 1.15 in at most 5 % of the checks, over all references.
3. **Quiet, pulp mill:** at most 2 of the 9 machines ever leave 1/1.15 to 1.15.

**Refuted** when 2 or 3 fails: then the drift of healthy machines is as large as the sought change, and a fixed limit cannot separate them. In that case the smallest limit that would meet 2 and 3 is reported.

## Log

- 2026-12-28: protocol written. Known before: the scatter of the pulp mill over months is about 9 % (value-scatter study), so criterion 3 may well fail. Nothing was known about the drift of the compressor.
- 2026-12-28, first run: criterion 2 passed (the ratio of the compressor never left 0.876 to 1.059 in up to six months, 31 references). Criterion 1 **failed**: every rise was found, but all 20 healthy runs of the three steps at 4 % scatter gave a notice. Criterion 3 **failed**: 8 of 9 machines left ±15 %, so the rule with a limit of 1.15 is **refuted**.
- Seen in the tables afterwards:
  - *Steps, 4 %:* the bands of the neighbouring levels 1.0 and 1.3 grow into each other, because each band learns every window near its edge. The centers then wander without any change of the machine. The state-band study has the same weakness.
  - *Pulp mill:* many "healthy" records come from a bearing beside a damaged one on the same machine. Others are standstills with an RMS near zero that the files label as healthy. Among the `train` files (new bearing) without these cases the highest ratio is 1.28, except in case 9, where it rises to 1.9 and 2.2. Its last record is of 2021-11-08; the next file of the same bearings (case 2) begins on 2021-12-01 and is labelled as damaged throughout. Damaged bearings reach 1.3 in 8 of 10 cases.

## Second round, written before its run

Two changes follow from the tables above and are tested on data that this study has not touched:

1. **`apart`:** a level learns only the windows that are closer to its own center than to any other center, on the logarithmic scale. Otherwise the rule is the same. Fresh seeds 20 to 29.
2. **Rises only, limit 1.3.** The limit was chosen by looking at the pulp mill, so the mill cannot confirm it. The test uses the run-to-failure rigs XJTU-SY and IMS (27 bearings, RMS at the 10 kHz of the node, reference: median of the first 10 values, center: median of the last 10, 3 checks in a row). Ratios of these rigs were not looked at before. The earlier run-to-failure study used a limit of 2.0 on them.

**Passed when**

4. `apart` with the limit 1.15 meets criterion 1 on the fresh seeds, and criterion 2.
5. On the rigs a limit of 1.3 gives a notice in the **first third** of life in at most 10 % of the bearings, and before the **end** in at least 90 % of the bearings with a documented fault.

Reported beside it: the limits 1.5 and 2.0. The rigs run at high overload, so times to failure say nothing about real machines.
- 2026-12-28, second round, once: criterion 4 **passed** (all rises found, no notice without a change; compressor never outside). Criterion 5 **failed**: 18 of 19 damaged bearings found, but a notice in the first third in 4 of 27 bearings (15 %).
- Correction to the note on case 9 above: its drive side already passed 1.3 in August 2020, a month after the bearing change, and stayed around 1.3 until early 2021. Only the later rise from June 2021 fits an early damage.
- The columns `rise_*` of `mill.csv` (rises only) were added after round 2. The other figures of round 1 are unchanged by that.
- 2026-12-28, independent review with its own code: the tables of the mill and the rigs were reproduced. Added or corrected after it:
  - The smallest limit that meets criteria 2 and 3, asked for above, does not exist up to 2.0: there 4 machines still leave the range, 3 of them by rising.
  - The rule does not see a sudden rise, because values outside the band do not move the center (checked with +50 %).
  - Cases 1, 2, 9 and 10 are labelled as damaged from the first record, so their reference is not healthy.
  - The page now names the healthy bearings that a limit of 1.3 would have reported. The tests now cover the selection of the records and the references.
