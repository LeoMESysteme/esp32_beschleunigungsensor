# Protocol: how much do the 1 s values of real machines scatter?

Written on 2026-12-28, before any scatter was computed. It follows the [state-band study](../state_bands/PROTOCOL.md), which assumed a scatter of 2 % within one level and found that its bands are of little use at 5 % and of none at 10 %. PC study only, no new download, no board, no new rule.

## Question

Does the RMS value over about 1 s of a machine that runs at a constant state scatter by about 2 %, and does a band learned from such values notice a rise by 20 %?

Known before: sizes, sampling rates, record lengths and labels of the files. No recording in the project holds several minutes of 1 s values of a running machine without a pause. So three partial views are combined.

## Definitions

- **Value:** RMS of one record or of one window of 1 s, at the 10 kHz of the node (less where the source has less).
- **Scatter:** robust standard deviation (1.4826 x MAD) of the logarithm, in percent.
- **Short:** the same of the differences between neighbours, divided by the square root of 2. It leaves out slow wander.
- **Unit:** one bearing, or one bearing position of a machine. Several axes, loads or repeats of a unit are reduced to their median. Units on the same rig are not independent, so every figure names the number of rigs or machines.

## Views

| View | Source | What it shows | What it cannot show |
| --- | --- | --- | --- |
| Seconds, laboratory | CWRU file 98, HUST `N`, UORED `H`, Paderborn healthy, Madrid `EE`, sensor `Rod_1`; 4 to 58 s each | neighbouring 1 s windows | minutes and hours |
| Seconds, factory | SCA pulp mill, label 0, every record of at least 3 s cut into 1 s windows | neighbouring 1 s windows of 9 real machines | minutes and hours; band below 3 kHz |
| Minutes to days, laboratory | XJTU-SY (1.18 s each minute, 15 bearings, 2 axes), IMS (0.92 s every 5 to 20 min, 12 bearings) | wander at constant speed and load over the length of a learned set | real production; two rigs only |
| Days to months, factory | SCA, label 0, speed within ±5 % of the median of the file | an upper limit: production, speed and season included | what happens within an hour |

- Of XJTU-SY and IMS only the **first third** of the life of a bearing is used, because the end holds the damage. Damage or running-in within that third stays in the figures.
- Ottawa is left out (speed changes on purpose). Case 11 `train` of SCA is the same file as case 8 `train` and counted once.
- **Floor of the own chain:** the 24 h rest test of 2026-12-11 (noise only) and the 160 Hz tones of the shaker series of 2026-12-22.

## Finding test

Only for the third view, with series of at least 150 values in the first third. The band of the state-band study for one level, unchanged (`state_bands.bands`, quantiles 1 and 99 %, 3 spreads, at least 6 %). It learns 100 values and judges the next 50, then moves on by 50. The judged values are multiplied by 1.0, 1.1, 1.2, 1.3, 1.5 and 2.0. **Found** means a run of more than 3 values above the band, where a single value inside does not end the run. The share is averaged per bearing first.

Known weakness: the values lie minutes apart, not 1 s. Slow wander therefore looks larger here than in one hour on the node, so the test is on the careful side.

## Answer

1. **"2 % is tenable"** when the median scatter within blocks of 100 values of the third view is at most 2 % for XJTU-SY and for IMS, and the median short scatter of the factory machines is at most 2 %.
2. **"+20 % can be found on a steady machine"** when the finding test finds it in at least 90 % and gives a notice without a change in at most 5 % of the blocks, for XJTU-SY and for IMS.
3. The fourth view is reported without a criterion.

A criterion that is not met is reported as not met.

## Log

- 2026-12-28: protocol written.
- 2026-12-28, run: **both criteria not met.** Scatter in blocks 1.35 % (IMS) and 3.66 % (XJTU-SY), neighbouring seconds in the factory 2.57 %. +20 % found in 96.7 and 51.6 %, notices without a change in 2.6 and 0 %.
- Deviations and things the protocol left open:
  - Eight XJTU-SY bearings have fewer than 100 values in the first third. Their whole third was taken as one block. The seven others alone give 4.46 %, so the answer does not depend on it.
  - Three machines of the pulp mill have records shorter than 3 s and are missing in the second view (6 instead of 9 machines).
  - Two of the six machines were recorded up to 200 and 250 Hz only. Steady noise of that bandwidth already scatters by about 3 % (1/(2√(BT))). Without them the median is 2.04 %. The figure of the criterion includes them.
- After the run: `probe.py` added (share of the wander, state bands and finding test on computed values at 1 to 5 % scatter). No criterion rests on it.
- 2026-12-28, independent review with its own code: all key figures reproduced. Corrected after it: the page had said that recorded values do worse than computed ones and that typical machines lie below the edge. Neither was supported, because the bearings of the finding test scatter by 4.5 and not by 3.7 %. The tests now cover the selection of the records and the criteria.
