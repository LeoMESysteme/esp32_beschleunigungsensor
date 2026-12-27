# Protocol: one band per operating state

Written on 2026-12-27, before the first run of the model. It follows the [load-cycle study](../load_cycle/PROTOCOL.md) and tests the first open point of the [baseline design](../../../docs/firmware/baseline-v2-design.md#11-open-points). PC study only: the firmware does not change.

## Question

A machine that switches on demand has no fixed cycle, but it has a few levels, for example off, idle and loaded. Does one band per level find a change inside one level that the single band misses, without more false notices?

## Models

| Name | What it is |
| --- | --- |
| `flat` | The single band of the load-cycle study: quantiles 1 and 99 %, `k` = 3 window spreads, continuous learning over 3,600 values. A simplified form of the firmware |
| `states` | New, below. It stands beside `flat`, which stays responsible for fast events |

`states` works on the 1 s RMS values of one channel, on a logarithmic scale:

1. **Steady windows:** a window that differs clearly from a neighbour is a transition and is not used to find the levels.
2. **Levels:** peaks of the histogram of the steady windows, separated by clear valleys. One to four levels with at least 5 % of the time each. With a single level the model stays off.
3. **Band per level:** the same rule as `flat` on the windows of that level, learned continuously from its own last 3,600 windows.
4. **Transitions:** learning also gives the longest run of windows outside every band. A run may last 1.5 times as long, at least 3 windows.
5. **Notice:** a run outside every band that lasts longer. It is slow and never an event.

There is no clock, no phase and no order of the levels. The values above are those of the first variant. The log names what changed during development.

**Counting:** for both models notices less than 1 h apart are one episode. All figures below count episodes.

## Data

**Computed series** as in the load-cycle study (window scatter 2 %, level wander ±3 % over 9 h, all **assumed**), learning 1 h or 12 periods, then 24 h:

- *Regular:* courses on/off and three steps, mean period 47, 180 and 600 s, scatter of the cycles 0, 1, 3, 5, 10 and 25 %.
- *On demand:* on/off with exponentially distributed pauses, and a compressor-like machine with three levels (loaded, idle, off) and exponentially distributed times off.
- *Single level:* sine course, correlated scatter, slow random wander.
- *Rare level:* on/off with a third level about every 6 h, mostly absent while learning.

**Recorded machine:** motor current of the train compressor (MetroPT-3), same blocks and same excluded failures as before. Blocks that begin before 15 April 2020 (52) are for development, the later ones (101) for the final run. The earlier study ran another model once on all of them. It is no vibration.

**Change:** from a random moment on, one level rises by 20 %, the others stay. In the recording the level is chosen by fixed limits of the current (below 1.5 A off, below 4.7 A idle, else loaded), not by the model.

Development uses seeds below 1000. The final run uses seeds from 5000, once.

## Passed when (final run)

1. **Quiet, computed:** `states` gives at most 0.1 episodes per day over all regular and on-demand runs, and no combination above 1 per day.
2. **Quiet, recorded:** `states` gives at most 0.1 episodes per day and not more than `flat`.
3. **Finds, computed:** a rise by 20 % in one level is found within 6 visits of that level in at least 90 % of the regular and on-demand runs, and in at least 30 percentage points more than with `flat`.
4. **Finds, recorded:** the same rise in the idle and in the loaded level is found within 6 visits in at least 30 percentage points more of the blocks than with `flat`, for each of the two levels. Blocks without a visit after the change are left out. Reported beside it: how often the same span shows an episode without any change.
5. **Single level:** at most 0.1 episodes per day for each kind.

The rare level is only reported: a level that was never learned must give a notice. A failed criterion is reported as failed.

## Log

- 2026-12-27: protocol written. Seen before: the histogram of the current in the development blocks and 300 values of one of them.
- 2026-12-27, development on seeds 0 to 5 and the 52 early blocks. Computed: 228 days, 570 changes; recorded: 32.6 days. The single band gave 0.20 and 1.93 episodes per day, and found 22 % (computed), 12 % (idle) and 15 % (loaded). `states`:

  | Variant | Computed, per day | Found | Recorded, per day | Found idle / loaded |
  | --- | ---: | ---: | ---: | ---: |
  | 1: as described above, windows compared with their neighbours | 0.19 | 75 % | 0.89 | 31 / 92 % |
  | 2: windows compared over 3 before and 3 after, levels under 2 % instead of 5 % left out and no longer merged with a neighbour, margin at least 6 % | 0 | 83 % | 0.18 | 80 / 96 % |
  | 3: offset before the logarithm 3 instead of 2 % (**kept**) | 0 | 83 % | 0.15 | 82 / 96 % |
  | 4: as 3, and a notice when a level stays away three times as long as ever learned (dropped: more false notices, little gain) | 0.004 | 84 % | 0.25 | 96 / 96 % |

- Known before the final run: a rise from 1.0 to 1.2 ends inside the band of the next level at 1.3 and is found in 8 % only. Neither the criterion nor the course was changed for that, so criterion 3 is expected to fail.
- Frozen before the final run: `state_bands.py` SHA-256 `bbe2091845feb108cd592dcbb3ffa3c4b5abfe61fe94a2056a88bd47d925cdc2`, `study.py` `755877dc30195ff9b757da14ab79041b42955a4bcb690a7bd251922b9fe87866`.
- 2026-12-27, final run, seeds 5000 to 5019 and the 101 later blocks, once: criteria 1, 4 and 5 passed. Criterion 2 **failed** (8 episodes in 52.8 days, 0.15 per day). Criterion 3 **failed** (82 % instead of 90 %; the middle level of the three steps is found in 7 %, all others in 99.7 to 100 %).
- 2026-12-27, after the final run: `probe.py` added for the scatter of the values, the distance of the levels, other sizes of the change and the list of the notices in the recording. No criterion rests on it.
- 2026-12-27, independent review with its own code: all tables reproduced, no use of a change before its start, no overlap of development and final data. Corrected after it:
  - A notice was dated one window too early when that window lay inside a band. Fixed in `state_bands.py` (new SHA-256 `5f4abf5d565251936267e1e70f62a4ee9773c173d4fc96863ca400d3cc4f3e29`). The final run was repeated with the same seeds: all figures equal, one notice of the development blocks moved by 10 s.
  - Slow rises added to `probe.py`: they are learned and not reported. The protocol had only asked for sudden changes.
  - The hits of the single band on the compressor are no more than its ordinary notices. With every notice counted singly, criterion 4 passes narrowly (33 and 31 points).
  - The tests now fail for a wrong run limit, margin, memory, date of a notice, missing filter of the transitions, and for a block that is learned before it is judged.
- Variants 1, 2 and 4 were not kept as code. The log above describes them; only their figures remain.
