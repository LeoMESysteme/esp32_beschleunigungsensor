# Load-cycle model: follow the phase instead of freezing it

[Project overview](../../README.md) · [Baseline v2](../firmware/baseline-v2-design.md) · [Event detection](../firmware/ereigniserkennung.md) · [Live view](../live-view.md)

**Result, 2026-12-27: a model that follows the phase works on computed machines with a steady cycle, and failed on the recording of a real compressor.** It is also not quiet enough when the length of the cycles scatters by 3 to 5 %. This is a PC study. Firmware and simulator are unchanged, and the model should not go into the firmware in this form.

Some machines work in a slow, repeating load cycle: a press, a pump that switches on and off, a conveyor with a fixed program. The firmware learns one band that contains the whole cycle. That is quiet, but a wrong level in the idle part or a cycle that comes too early stays inside the band. The [live view simulator](../live-view.md#try-a-trigger-without-hardware) shows a model that knows the cycle. The question was whether such a model can run for a day without false notices.

![Three charts. Top left: over 24 hours the frozen model is wrong by up to more than one cycle, the model that follows the phase stays near zero. Top right: the new model finds 98 % of the timing changes on steady machines, 12 % when the cycles scatter by 3 %, and 96 % of the level changes; the single band finds none, none and 47 %. Bottom: the motor current of a train compressor, once with regular pauses and once with irregular ones.](figures/load-cycle-model.svg)

*Figure 1. Top: computed machines. Bottom: recorded motor current, data set [MetroPT-3](https://archive.ics.uci.edu/dataset/791/metropt+3+dataset) by Davari, Veloso, Ribeiro and Gama, CC BY 4.0.*

## What the new model does

1. **Learn** the period from the autocorrelation and the mean course of one cycle in 32 steps. The memory is bounded to 4,096 values, whatever the learning time.
2. **Follow** the machine: four times per cycle it compares the last cycle with the learned course and corrects phase and period. Clock tolerance and slow changes of the period therefore do not add up.
3. **Freeze** only the course, the level and the normal scatter. The learned cycle is a reference, like the [planned health reference](../firmware/baseline-v2-design.md#6-reference-and-health). The band that adapts continuously stays beside it, so freezing and continuous learning no longer contradict each other on paper.
4. **Report slowly.** *Timing*, *level* and *lost cycle* are notices after one or two cycles, never events with raw data.
5. **Refuse** when there is no clear cycle.

## Results

The [protocol](../../tools/research/load_cycle/PROTOCOL.md) with the criteria was written before the first run. The final run used fresh seeds once: 540 healthy days, 540 timing jumps and 540 level rises on machines with cycles of 47, 180 and 600 s, and 80 days of irregular machines.

| Criterion, fixed beforehand | Result | |
| --- | --- | --- |
| At most 0.1 false notices per day on healthy machines | 0.08 | passed |
| Jump by a quarter cycle found within 4 cycles, scatter of the cycles 0 or 1 % | 98 % of 360 | passed |
| Level rise by 20 % found within 6 cycles | 96 % of 540 | passed |
| Switches on for machines with a steady cycle | 98 % of 540 | passed |
| Refuses, or stays quiet, without a steady cycle | refused in all 80 | passed |
| At most 0.1 notices per day on the recorded compressor | **0.20** | **failed** |

- **Quiet means 42 false notices in 540 days,** in 20 of the runs. The runs with a scatter of 3 % caused 40 of them.
- **The model of the simulator** switched on in 65 % of the computed machines and then gave 775 false events per day on average. How many depends on the assumed wander: without any wander of period and level it is 0 to 56 per day (median, sine course). So the frozen phase is not the only cause; the frozen level adds to it.
- **One band without a phase,** a simplified form of the band in the firmware, was quieter on the computed machines (4 events in 540 days). It found 47 % of the level rises and no change of timing. It is not made for timing.

### How far this carries

These checks were added after an independent review of the final run ([table](../../tools/research/load_cycle/results/probe.csv)). They use fresh seeds, and no criterion rests on them.

| Scatter of the cycles | False notices per day | Model switched on |
| --- | ---: | ---: |
| 3 % | 0.19 | 87 % |
| 4 % | 0.26 | 68 % |
| 5 % | 0.19 | 34 % |
| 10 % | 0 | 6 % |

- **Between 3 and 5 % the model is not quiet enough.** It neither works reliably nor refuses reliably. The protocol tested irregular machines only at 25 %, which was too easy.
- **Smaller changes are found less often:** a jump by 0.15 cycles in 89 %, a level rise by 10 % in 65 % of the runs with a scatter of 0 or 1 %. The direction of the change makes no difference.

### The recorded compressor

The compressor of a train fills an air tank and pauses until the pressure has dropped. Rows come every 10 s from February to August 2020. The model saw 153 stretches with 10 h of learning each and 85.5 days of watching, without the reported failures.

- **It refused 138 of 153 stretches.** In most of them the pauses scatter too much.
- **In the 15 others it gave 17 notices in 10.5 days,** 14 for timing and 3 for level. That is 1.6 per day in use.
- **The count is flattering.** A lasting deviation counts once. In the four stretches with timing notices the timing was outside the limit in 22 to 71 % of the comparisons.
- **Five of the notices may be justified:** maintenance took place on 8 June while the model was learning. Without that stretch 12 notices remain, 0.14 per day, and the criterion still fails.
- **Why the refusal is not enough:** ten hours with regular pauses do not promise that the next day is regular too.

## What follows

- **Do not port this model.** Tuning it on this recording would only fit one machine.
- **More promising for machines that switch on demand:** one band for each operating state, or a signal for the start of the cycle from the machine or the gateway ([open points of the design](../firmware/baseline-v2-design.md#11-open-points)). The first was [tested afterwards](state-bands.md).
- **Where the model could still help:** machines with a fixed program. That needs a vibration recording of such a machine over several days, and a second look at the timing notice, which causes most false notices.
- **For the simulator:** its phase model stays a demonstration. It must not be taken as a promise of what the node can do.

## Limits

- **The computed machines are assumptions:** courses, scatter of 2 % between windows, wander of period (±1 %) and level (±3 %). Real machines may be worse, as the compressor shows.
- **The compressor data is motor current, not vibration,** with one value every 10 s. It tests the timing, not the level of an acceleration sensor. One compressor does not stand for all machines.
- **One channel only.** Nine channels would give more chances for false notices.
- **The rates are averages.** The weakest combination found 80 % of the timing changes (on/off, 600 s, 1 %) and 70 % of the level rises (steps, 180 s, 3 %).
- **The *lost cycle* notice never fired,** neither falsely nor rightly. No test aimed at it.
- **Compute time and memory on the node were not measured.**

## Rebuild

```powershell
.venv\Scripts\python.exe tools\research\load_cycle\run.py final
```

`run.py dev` uses the development seeds, `probe.py` makes the later checks. `recorded.py` and `figure.py data` need the CSV file of MetroPT-3 (208 MB, not in the repository; ZIP file SHA-256 `aab991a9…721a`). The tables are in `tools/research/load_cycle/results/`, the tests in `tests/test_load_cycle.py`.
