# How much 1 s values scatter

[Project overview](../../README.md) · [One band per operating state](state-bands.md) · [Baseline v2](../firmware/baseline-v2-design.md) · [Bearing data from factories](factory-bearing-data.md)

**Result, 2026-12-28: the assumed scatter of 2 % is too optimistic.** At constant speed and load the RMS values scatter by 1.4 % on one test rig and by 3.7 % on another, and by 2.6 % between neighbouring seconds on six factory machines. A band learned from such values finds a rise by 20 % reliably only on the quiet rig. A rise by 30 % is found in about 91 % of the cases on the restless one and in 99 % on the quiet one. The firmware is unchanged.

The node learns the normal range of each value from its scatter. The studies on [load cycles](load-cycle-model.md) and on [one band per operating state](state-bands.md) had to assume that scatter, because the project has no long recording of a running machine. This page measures it in the data sets that are already there.

![Left: scatter of the 1 s values per bearing or machine. Own chain with a 160 Hz tone 0.2 %, laboratory seconds 1.1 %, factory seconds 2.6 %, IMS rig 1.4 %, XJTU-SY rig 3.7 %, factory machines over days to months 9.2 %. Right: share of blocks in which the band notices a rise. At +20 % the IMS rig reaches 97 % and the XJTU-SY rig 52 %, at +30 % 99 and 91 %.](figures/value-scatter.svg)

*Figure 1. Left: every dot is one bearing or machine, the median of its axes. Right: the band of the [state-band study](state-bands.md#what-it-does) for a single level, on recorded values multiplied by the rise.*

## What was measured

**Scatter** is the robust standard deviation of the logarithm of the RMS values. The [protocol](../../tools/research/value_scatter/PROTOCOL.md) with definitions and criteria was written before the first figure was computed. No recording holds minutes of 1 s values without a pause, so four partial views stand side by side:

| View | Units | Scatter, median (range) |
| --- | --- | ---: |
| Neighbouring seconds, five laboratory rigs | 28 bearings | 1.1 % (0.3 to 6.7) |
| Neighbouring seconds, pulp mill | 6 machines | 2.6 % (1.7 to 5.8) |
| 1 value every 5 to 20 min, blocks of 100, IMS rig | 12 bearings | 1.4 % (1.0 to 3.0) |
| 1 value per minute, blocks of up to 100, XJTU-SY rig | 15 bearings | 3.7 % (1.5 to 40) |
| 1 value every few hours to days, pulp mill | 9 machines | 9.2 % (2.5 to 19) |

| Criterion, fixed beforehand | Result | |
| --- | --- | --- |
| 2 % is tenable: median at most 2 % on both rigs and between neighbouring seconds in the factory | 1.4, **3.7** and **2.6 %** | **not met** |
| +20 % found in at least 90 % of the blocks, at most 5 % with a notice without a change, on both rigs | IMS 97 % (2.6 %), XJTU-SY **52 %** (0 %) | **not met** |

## What it means

- **The sensor is not the limit.** With a steady 160 Hz tone on the shaker, 34 values of the shaken axis scatter by 0.1 to 0.2 %. Where only noise is left, at rest or across the shaking, it is about 1 %.
- **The edge for +20 % lies between 3.5 and 5 %** ([later check](../../tools/research/value_scatter/results/probe.csv) with computed values). In the finding test the share falls from 94 % at a scatter of 3.5 % to 34 % at 4.5 %. One band per operating state, with a longer learning time, falls from 98 % at 4 % to 33 % at 5 %.
- **The recorded result fits that:** the five XJTU-SY bearings long enough for the finding test scatter by 4.5 % in the median, and 52 % of the rises were found.
- **Averaging helps only in part.** It removes the scatter between neighbours, but not the slow wander. On the XJTU-SY rig the wander is 2.5 of 3.7 % over all bearings and 1.5 of 4.5 % over the seven long ones, on the IMS rig 0.7 of 1.4 %. Neighbours are minutes apart there, so this does not show what averaging over seconds would gain.
- **Over months the level of a factory machine moves by about 9 %,** at a speed within ±5 %. Production, temperature and season are in that figure. A reference that never changes has to allow for it.

**Realistic promise for now:** a lasting sudden rise by 30 % can be found on most steady machines, one by 20 % only on quiet ones. There are exceptions: one XJTU-SY bearing shows +30 % in 64 % of the blocks, one IMS bearing +20 % in 71 %. For slow rises see the [fixed reference](level-reference.md).

## Limits

- **Values within one hour of a real machine are still missing.** The factory data shows seconds or days, the rigs show minutes but no production. Only a vibration recording over hours to days closes that gap.
- **Two rigs are not many machines.** The bearings of one rig are not independent, and only five XJTU-SY bearings were long enough for the finding test.
- **The first third of a bearing's life counts as healthy.** One XJTU-SY bearing scatters by 40 % in it, probably because its damage had already begun. The median hardly depends on it.
- **Short lives weigh in:** eight of the 15 XJTU-SY bearings have fewer than 100 values in the first third, so their whole third is one block. The other seven alone give 4.5 %.
- **The factory seconds cover a narrow band:** 200 to 2,000 Hz. The three machines recorded with a wider band have records that are too short. In 200 and 250 Hz, the band of two machines, even perfectly steady flat noise scatters by about 3 % from second to second. Without these two the median is 2.0 %. With the 5 kHz of the node the effect is 0.7 % for flat noise.
- **Only the RMS value was examined,** not peak and kurtosis, which scatter more.

## Rebuild

```powershell
.venv\Scripts\python.exe -I tools\research\value_scatter\scatter.py docs\lokal
```

`probe.py` makes the later checks, `figure.py` draws the figure. The recordings stay outside the repository. The 10 kHz values of XJTU-SY and IMS come from the loader of the run-to-failure study (commit `7443427`), the others from the loaders in `tools/research/factory_data` and `order_analysis`. The tables are in `tools/research/value_scatter/results/`, the tests in `tests/test_value_scatter.py`.
