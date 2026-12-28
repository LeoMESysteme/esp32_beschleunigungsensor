# A fixed reference per operating state

[Project overview](../../README.md) · [One band per operating state](state-bands.md) · [How much 1 s values scatter](value-scatter.md) · [Baseline v2](../firmware/baseline-v2-design.md#6-reference-and-health)

**Result, 2026-12-28: a fixed reference finds slow rises that the learning bands miss, but real machines need a wide limit.** On computed machines a rise by 20 % over a day or a week was found every time. On recorded vibration a limit of 15 % is refuted: bearings labelled healthy left it on 8 of 9 pulp mill machines. A limit of 1.3 showed 8 of 10 damaged bearings there, the planned warning at 2.0 only 4, but 1.3 also came for 7 of 32 bearings labelled healthy, against 5. The firmware is unchanged.

Bands that learn along follow every slow change. Wear is slow, so a [band per operating state](state-bands.md#slow-changes-are-learned-not-reported) never reports it. The [design](../firmware/baseline-v2-design.md#6-reference-and-health) therefore plans a reference that stays fixed and warns when the level doubles. This study asks whether a much smaller rise can be reported.

![Left: levels of a compressor stay within a few percent of their reference for 200 days, while two new bearings of a mill machine drift. The drive side goes to 1.4 within weeks, the free side to 1.15; both return to 1.0 and rise to about 2 after a year. Right: share of pulp mill bearings with a lasting rise beyond a limit. At 1.15: 6 of 17 new, 6 of 15 other healthy and 8 of 10 damaged bearings; at 1.3: 2, 5 and 8; at 2.0: 1, 4 and 4.](figures/level-reference.svg)

*Figure 1. Left: motor current of the compressor, daily median, against the first day; RMS of two bearings of mill machine 9, median of 10 records. Drops to the lower edge are standstills. Right: rises only. Data: [MetroPT-3](https://archive.ics.uci.edu/dataset/791/metropt+3+dataset) and [SCA pulp mill](https://data.mendeley.com/datasets/tdn96mkkpt/1), both CC BY 4.0.*

## What it does

1. **Learn the levels** as in the state-band study. The median of each level becomes its reference and never changes.
2. **Follow each level** with its learning band. The band says which level a value belongs to, the median of its last 3,600 values is the center.
3. **Compare every 10 min:** ratio = center / reference. A level near zero (machine off) is left out.
4. **Give a slow notice** when the ratio of a level lies beyond the limit three times in a row.

**It sees slow changes only.** A sudden rise by 50 % leaves the band, is not learned and therefore does not move the center: no notice. The [band per level](state-bands.md) has to stand beside it for that.

The pulp mill and the test rigs have no known operating states. There a plain running median was used instead: 10 records against the first 10, three times in a row beyond the limit.

## Results

The [protocol](../../tools/research/level_reference/PROTOCOL.md) holds both rounds. The criteria of each were written before it ran.

| Round | Criterion | Result | |
| --- | --- | --- | --- |
| 1 | Computed, limit 1.15: +20 % over 1 and 7 days found in at least 90 %, notices without a change in at most 5 % | found in 100 %; at 4 % scatter a false notice in **33 %** of the runs | **failed** |
| 1 | Compressor, limit 1.15: outside in at most 5 % of the checks | 0 % with 31 references, up to seven months | passed |
| 1 | Pulp mill, limit 1.15: at most 2 of 9 healthy machines leave it | **8 of 9** (7 with rises only) | **failed, refuted** |
| 2 | Levels kept apart, fresh seeds: criteria 1 and 2 again | found in 100 %, no false notice | passed |
| 2 | Limit 1.3 on two run-to-failure rigs: a notice in the first third of life in at most 10 % of the bearings | **4 of 27** (15 %) | **failed** |
| 2 | The same: at least 90 % of the damaged bearings noticed before the end | 18 of 19 (95 %) | passed |

- **One correction was needed.** All false notices of the first criterion came from one machine whose levels lie close together (1.0 and 1.3). Their bands grew into each other. In round 2 a level learns only the values that are closest to its own center.
- **One reference for the whole machine is not enough** when the load changes. The daily median of the compressor moves between 0.02 and 5.7 A, because the share of idle time changes. On the computed machine that resembles it, a single reference gave a false notice in every run.
- **The levels of the compressor are very steady:** typically 1 % away from the reference after 30 days, at most 12 %. It is motor current, though, not vibration.

### Which limit separates healthy from damaged

Pulp mill, rises only, records with the speed within ±5 %. These figures were looked at after round 1. **No limit up to 2.0 meets the criterion:** even at 2.0, bearings labelled healthy rise beyond it on 3 of 9 machines, and with drops on 4.

| Limit | New bearing (17) | Beside a damaged one or before the damage (15) | Damaged bearing (10) |
| --- | ---: | ---: | ---: |
| 1.15 | 6 | 6 | 8 |
| 1.2 | 5 | 6 | 8 |
| **1.3** | **2** | 5 | **8** |
| 1.5 | 2 | 5 | 7 |
| 2.0 | 1 | 4 | 4 |

- **Both new bearings beyond 1.3 belong to machine 9.** Its drive side went to 1.4 within the first weeks, for no known reason, and stayed near 1.3 for half a year. From June 2021 both sides rose steadily. The next file of the same bearings begins in December 2021 and is labelled as damaged, so that second rise may be real.
- **The middle column is no count of false alarms.** The files call a bearing healthy also when the bearing next to it is damaged, and the vibration reaches both.
- **Four of the ten damaged bearings were labelled as damaged from the first record,** so their reference is not a healthy one. Of these, 1.3 shows 3 and 2.0 shows 1. Of the six with a healthy start, it is 5 and 3.
- **Two damaged bearings never got louder than 1.2** (cases 1 and 4). The level alone cannot find them; the [bearing diagnosis](factory-bearing-data.md) can.
- **On the rigs** 1.3 and 2.0 find the same 18 of 19 damaged bearings. The four early notices at 1.3 come from two bearings that were already failing in their first third and two whose level changed within the first quarter, probably while running in. At 2.0 there is one, so on the rigs 2.0 is the better limit.

## What follows

- **Nothing was built in.** The planned limits of 2.0 and 4.0 stay the default.
- **Worth a decision:** a hint at a ratio of about 1.3 below the warning at 2.0. It would have shown 8 instead of 4 of the 10 damaged bearings in the pulp mill. It would also have come for 2 of 17 new and 5 of 15 other bearings labelled healthy, on 4 of 9 machines, so it could only ask someone to look and not raise an alarm. The rigs did not confirm it.
- **Level and [bearing diagnosis](factory-bearing-data.md) complement each other.** The diagnosis named seven of the ten damaged mill bearings, all but cases 3, 5 and 10. A level of 1.3 shows these three, so both together reach all ten; with 2.0 it is eight. This was put together afterwards from the finished tables. The diagnosis used a lower envelope band than the node on six of the seven, and the price of 1.3 stays as above.
- **The reference needs a new start** after running-in and after every bearing change. Two of the four early notices on the rigs probably came from running in.
- **Machines with several loads** need one reference per level, with the levels kept apart.

## Limits

- **No vibration recording of a machine with several operating states exists here.** The compressor stands for the levels, the pulp mill for the drift of vibration. The combination is untested.
- **The compressor recording has now been used in three studies,** and the limit 1.3 was chosen on the pulp mill data that it is judged on.
- **Computed machines wander by ±3 % around a steady mean.** They cannot show a slow drift of a healthy machine, so their quiet runs say little about it.
- **RMS only.** Peak and kurtosis were [tested afterwards](health-limits.md): peak shows two more damaged mill bearings, kurtosis none beyond that.
- **Memory and compute time on the node were not measured.**

## Rebuild

```powershell
.venv\Scripts\python.exe -I tools\research\level_reference\reference.py docs\lokal\datasets
```

`second.py` makes round 2 with the same argument, `figure.py` draws the figure. Each takes about a minute. The data stays outside the repository. The tables are in `tools/research/level_reference/results/`, the tests in `tests/test_level_reference.py`.
