# One band per operating state

[Project overview](../../README.md) · [Baseline v2](../firmware/baseline-v2-design.md) · [Load-cycle model](load-cycle-model.md) · [Event detection](../firmware/ereigniserkennung.md)

**Result, 2026-12-27: one band per level finds sudden changes that a single band misses, and it works without a fixed cycle. It still failed two of five criteria.** On the recording of a real compressor it gave 0.15 instead of at most 0.1 false notices per day. A level that rises onto its neighbour stays unseen, and so does a slow rise over hours. This is a PC study, and the firmware is unchanged.

Many machines have a few levels: off, idle, loaded. The firmware learns one band that contains all of them. A machine that idles 20 % louder than before then stays inside the band, because the loaded machine is louder still. The [load-cycle model](load-cycle-model.md) tried to solve this with the timing of the cycle and failed on a compressor that switches on demand. This study uses no timing at all.

![Top: motor current of a compressor with three levels. A band lies around each level, while the single band covers the whole chart. Bottom left: a rise of one level by 20 % is found in 82 % of the computed cases with one band per level and in 21 % with a single band; for the compressor in 90 and 98 % against 22 and 26 %. Bottom right: the share found falls quickly when the values scatter by 5 or 10 % instead of 2 %.](figures/state-bands.svg)

*Figure 1. The top shows a recorded block whose loaded band is about as wide as usual. Top and bottom left: data set [MetroPT-3](https://archive.ics.uci.edu/dataset/791/metropt+3+dataset) by Davari, Veloso, Ribeiro and Gama, CC BY 4.0, and computed machines. Bottom right: computed machines.*

## What it does

1. **Find the levels** in the learning time: peaks in the histogram of the 1 s RMS values, without the windows in which the machine changes its level.
2. **Learn one band per level** with the rule of the single band, continuously. A level that is seldom reached is not forgotten.
3. **Allow transitions:** values between the bands are normal for as long as learning has seen them, plus half of that time.
4. **Give a slow notice** when the values stay outside every band for longer. The single band stays beside it for fast events.
5. **Stay off** when the machine has only one level.

## Results

The [protocol](../../tools/research/state_bands/PROTOCOL.md) with the criteria was written before the first run. It lists all four variants that were tried. The final run used fresh seeds and later months of the recording, once.

| Criterion, fixed beforehand | One band per level | Single band | |
| --- | ---: | ---: | --- |
| Computed machines: at most 0.1 false notices per day | 0 in 760 days | 0.22 | passed |
| Compressor: at most 0.1 per day and not more than the single band | **0.15** | 2.95 | **failed** |
| Computed: one level +20 %, found within 6 visits, at least 90 % | **82 %** of 1,900 | 21 % | **failed** |
| Compressor: the same, at least 30 points more than the single band | idle 90 %, loaded 98 % | 22 %, 26 % | passed |
| Machines with one level: at most 0.1 per day | 0 in 60 days | 0.03 | passed |

- **Irregular cycles do no harm.** Cycles that scatter by 25 % and pauses of random length gave no false notice.
- **The missed changes have one cause.** A level that rises from 1.0 to 1.2 lies inside the band of the next level at 1.3 and was found in 7 %. All other levels were found in at least 99.7 % of the runs.
- **The single band looks worse here than in the firmware.** The study uses a simplified form without floors and without the rule for impacts. Its 2.95 notices per day must not be read as a figure for the node.
- **On the compressor the single band finds nothing.** Its 22 and 26 % are its ordinary notices: without any change the same time spans contain one in 22 and 27 % of the blocks. For one band per level that share is 1 and 2 %, so its hits are real.
- **Counting matters for the comparison.** Notices less than 1 h apart count as one. Counted one by one, the single band has a notice in 56 % (idle) and 67 % (loaded) of these spans, against 56 and 58 % without a change. The lead in the last but one row then shrinks from 68 and 72 to 33 and 31 points, just above the limit.

### The notices on the compressor

Eight notices came in 52.8 days ([list](../../tools/research/state_bands/results/recorded_notices.csv)). In six of them the current swings between the idle and the loaded level for about a minute. One is a value near zero that differs by 0.01 A, and one a pause that was too short to reach the off level. Whether any of them had a technical reason is unknown. In 3 of 101 blocks the model found only one level and stayed off.

### How far this carries

These checks came after the final run, with 20 runs per value ([table](../../tools/research/state_bands/results/probe.csv)). They use a machine with two levels and pauses on demand.

| Change of the lower / higher level | Values scatter by 2 % | 5 % | 10 % |
| --- | ---: | ---: | ---: |
| +10 % | 95 / 90 % | 0 / 0 % | 0 / 0 % |
| +20 % | 100 / 100 % | 25 / 40 % | 0 / 0 % |
| +50 % | 100 / 100 % | 100 / 100 % | 15 / 75 % |

- **The scatter of the values decides.** With 2 %, which is an assumption, small changes are found. With 10 % even a rise by half is found unreliably. Real values were [measured afterwards](value-scatter.md): 1.4 and 3.7 % on two test rigs, so 2 % is too optimistic.
- **Slow wander counts too:** with a wander of the level by ±20 % instead of ±3 %, a rise by 20 % is found in 60 %.
- **Levels need a distance:** at a ratio of 1.1 they are taken for one level, at 1.2 they are separated. A change of a level towards its neighbour is missed whenever it ends in the neighbour's band.
- **A drop is no easier:** the higher level at 0.8 is missed when the ratio of the levels is 1.2 or 1.3.
- **None of these computed cases gave a false notice.**

### Slow changes are learned, not reported

The bands learn continuously. On a computed machine with three levels, one level rose by 20 %, with 20 runs per value. Any notice counts.

| Time of the rise | Lowest level | Middle level | Highest level |
| --- | ---: | ---: | ---: |
| at once | 100 % | 100 % | 100 % |
| 1 h | 10 % | 70 % | 45 % |
| 6 h | 0 % | 5 % | 0 % |
| 24 h | 0 % | 0 % | 0 % |

**Wear is slow, so this model alone does not see it.** That is the task of the fixed [health reference](../firmware/baseline-v2-design.md#6-reference-and-health). A reference per level was [tested afterwards](level-reference.md): on computed machines it finds slow rises, but real machines need a wide limit.

**Neighbouring bands can grow into each other.** The same later study found it at levels of 1.0 and 1.3 with a scatter of 4 %: each band learns the windows near its edge, also those of its neighbour, and the centers wander within a day. Letting a level learn only the windows closest to its own center cured it there. The model of this page does not have that correction.

## What follows

- **Better suited than the load-cycle model** for machines that switch on demand, but not ready for the firmware.
- **Next useful step:** a vibration recording over several days on a machine with at least two levels. It shows how much the values scatter within a level, and whether the notices stay rare.
- **A signal from the machine or the gateway** that names the state would close the gap between neighbouring levels. Whether that is worth the wiring is a decision for the project owner.

## Limits

- **The compressor data is motor current, not vibration,** with one value every 10 s and 10 h of learning. One compressor does not stand for all machines.
- **The changes are computed,** also in the recording: the values of one level were multiplied by 1.2. No real damage was tested.
- **A level that was missing while learning gives notices** each time it appears: 3.9 per day in the 17 of 20 runs that had not learned a level that comes about every 6 h. The model does not learn it afterwards.
- **A level that no longer appears is not reported.** A notice for that was tried and dropped, because it raised the false notices on the compressor from 0.15 to 0.25 per day in the development blocks.
- **One channel only.** Nine channels give more chances for false notices.
- **Memory and compute time on the node were not measured.** Up to four levels need up to four times the learned values per channel.

## Rebuild

```powershell
.venv\Scripts\python.exe tools\research\state_bands\study.py final "<MetroPT3(AirCompressor).csv>"
```

`study.py dev` uses the development seeds and blocks, `probe.py` makes the later checks, `figure.py` draws the figure. Without the CSV file (208 MB, not in the repository; ZIP file SHA-256 `aab991a9…721a`) only the computed part runs. The tables are in `tools/research/state_bands/results/`, the tests in `tests/test_state_bands.py`.
