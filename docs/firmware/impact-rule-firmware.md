# Impact rule B in the firmware

Design note of 2026-12-19 for porting the recommended stage A rule for recurring impacts to the firmware. The rule, its numbers and its limits are in the [impact threshold study](impact-threshold-study.md), sections 5, 8, 9 and 10, and its [explainer](impact-threshold-explained.md). This note fixes what the firmware stores, sends and accepts. It does not repeat the study.

Owner decision of 2026-12-18: option B (`cluster_z4_run_v2` in `tools/research/impact_threshold/rules.py`, `z` = 4) is the default for slowly developing damage. The rule and its parameters stay configurable per preset, so a node can run:

| Option | Setting |
| --- | --- |
| A, stage A as before | `trigger impact off` (`monitor.impact_z` = 0) |
| B, default | `trigger impact 4` |
| C', more sensitive | `trigger impact 3` |
| D, wide stage A band | `trigger impact off`, `trigger quantile 99.9`, `trigger k 10` |

The anchor `R`, the learning of recurring impact levels (third version) and the gap gate are **not** part of this package (study, section 6.7).

## 1. Rule, as ported

Per channel, from the learned set the band task already keeps. Constants in `main/impact_rule.hpp`:

```text
split   = center + 6 × spread
n       = learned values above split            share = n / size of the learned set
active  = n ≥ 8, n ≥ (1 − q) × size and split > 0

A, B, C = quantiles 1 − share/2, 1 − 0.1587 × share, 1 − 0.02275 × share
body hi = quantile q × (1 − share)
f(x)    = x² − center² for RMS, x for peak and kurtosis
sigma   = max(ln(f(B) / f(A)), ln(f(C) / f(A)) / 2)
z_n     = z × (1 + (z² + 1) / n)

trigger      = max(stage A trigger, f⁻¹(f(A) × exp(z_n × sigma)))
end          = max(stage A end,     f⁻¹(f(A) × exp(0.75 × z_n × sigma)))
body trigger = max(body hi + k × spread, floor)
body end     = max(body hi + k/2 × spread, 0.8 × floor)
```

Without an active cluster the channel keeps the stage A lines, and its body lines equal them.

Sustained rise, per channel and window: `run` counts windows in a row above the body trigger. `longest` is the longest run that ended outside an event. While learning, `longest` is recomputed from the learned values whenever a band applies, as `rules.replay` does. Armed in continuous mode, a run that ends outside an event raises it. In fixed mode it is frozen at arming. A channel with an active cluster starts an event when `run ≥ longest + 2`. That event ends when its channel is back inside its body end line, and every other channel inside its end line, for `post_s` windows, or at `max_s`.

Differences from the replay of the study, chosen for the node:

- `run` and `longest` saturate at 255 (`uint8_t`). A channel whose longest learned run is 253 or more has no sustained-rise test.
- While learning, `longest` covers the exact part of the learned set, that is the last hour. The replay covers the whole learning time. Both are the same for learning times up to 1 h (default). With a longer learning time a rescan never shortens `longest`: the longer of the old and the new value stays, which can only make a sustained-rise event less likely.
- When `k`, a floor or `quantile` changes while armed, the body trigger moves. `longest` is then measured again in the learned values against the new line, again without shortening it. While an event is open the lines stay, and the search follows with them after its end. A new capture starts every `run` at 0, because runs are windows in a row. A new `quantile` or `horizon` has no effect on a restored band until a full learning time has passed, and none on a fixed band until the next relearn. The band is still saved with the new value, so that a restart does not reject it and leave the node learning. The replay has no such change.
- The band task counts the runs of a new band in advance (`prepare_runs()`), because reading an hour of values for nine channels in the capture task made the sensor FIFO overrun ([measurement](datenpfad-und-verarbeitung.md#23-when-a-recording-stops-by-itself)). The result is the same. The whole hour is still read in the capture task when `k` or a floor moves the lines, when monitoring is switched on or off, and when a band arrives more than 60 windows late. Since 2026-12-26 it reads one channel per block (`search_runs()`), so the result is there about 25 ms after the window. Until then no sustained rise can start, and neither the band group on the data port nor the saved band takes the values of that window ([measurement](datenpfad-und-verarbeitung.md#23-when-a-recording-stops-by-itself)). `events.py check` needs no change: it does not support a change of settings during a recording.
- After a restart the history is empty and `longest` comes from the saved band. It is not shortened until the history covers as many windows as the band.
- Armed, `longest` forgets nothing until the next relearn. The study proposed a forgetting per hour block, but never simulated it. The replay keeps it for the whole run as well.
- Lines are computed in `float`, the logarithms in `double`. The host test bounds the difference (section 5).
- A sustained-rise event is assigned to the channel with an active cluster that is furthest beyond its longest learned run. The replay takes the furthest channel of all, also one without a cluster; its end line would then be the ordinary end. The start window is the same.
- In rhythm mode (`trigger rhythm` above 0) only the RMS channels have the rule, as the window triggers of peak and kurtosis are off there.

## 2. Settings

| Field | Type | Range | Default | Effect of a change |
| --- | --- | --- | --- | --- |
| `monitor.impact_z` | `float` | 0 (off) or 2 to 8 | 4 | Restarts learning, like `trigger learn`, because the learned set was admitted under other end lines (study, section 9) |

`k`, `quantile` and the floors keep their meaning. `quantile` also sets how frequent impact windows must be to form a cluster.

### Presets

| Preset | `impact_z` | Reason |
| --- | --- | --- |
| `machine` | 4 | Owner decision of 2026-12-18 |
| `rail-carbody`, `rail-bogie`, `rail-axlebox` | 0 | Keep stage A until a vehicle recording shows how the rule behaves on rail data. Decide per preset after that recording |

### NVS compatibility

- Settings record format 5 appends `impact_z` (`f32`) to format 4: 85 bytes instead of 81, same two slots.
- A record of format 1 to 4 restores with `impact_z` = 0. The node keeps the behaviour it had before the update, and the setting stays readable and changeable. `preset machine` or `trigger impact 4` turns the rule on. Format 4 firmware reading a format 5 record reports `newer` and blocks saving, as for every newer format.
- Saved band layout 2 appends `impact_z` and, per channel, the cluster statistics (`members` `u16`, `A`, `B`, `C`, body hi `f32`) and `longest` (`u8`): 345 bytes instead of 170. It restores only with the same `impact_z`. A layout 1 band of older firmware restores only when `impact_z` is 0. The lines are recomputed from the restored statistics with the active `k` and floors, as for stage A today. Firmware with layout 1 reads a layout 2 band as unreadable and learns anew.

## 3. Shell, setup protocol and data port

| Area | Change |
| --- | --- |
| Shell | `trigger impact <z>` (2 to 8) and `trigger impact off`. `trigger` and `baseline` print the setting. `baseline` prints per channel the cluster size, body trigger, body end, run and longest run when the rule is on |
| Setup protocol | Field `monitor.impact_z` in describe, read, validate and apply, with effect `next_window` like `monitor.learn_s` |
| Band header STATUS | State bit 7 (128): impact rule on. Layout version stays 1 |
| Channel STATUS | Offsets 48 to 59, reserved today: body trigger (`f32`, 48), body end (`f32`, 52), cluster size (`u16`, 56, 0 without a cluster), run (`u8`, 58), longest run (`u8`, 59). Trigger and end at offsets 4 and 8 stay the ordinary lines, also during a sustained-rise event. That event ends at the body end line (offset 52) of its channel |
| EVENT | Flag bit 7 (128): started by a sustained rise. The threshold field then carries the body trigger, the end frame the body end |
| INFO | Unchanged. The value of `z` is read with the settings (`trigger`, setup read) |

The PC tools read these fields since 2026-12-22 (study, section 10, steps 4 and 5):

- `capture_xyz.py` decodes them when state bit 7 is set, and refuses a body line above the ordinary line of its channel.
- `events.py check` computes the lines, the clusters, the runs and the sustained-rise events and compares them with every band group and event. The frames do not carry `z`. The check assumes 4; pass `--impact 3` when the node ran with `trigger impact 3`. After a restart with a saved band, the lines come from the first band group until the first new band, because the frames do not carry the cluster quantiles.
- XYZ Live shows whether the rule is on, the channels with learned impacts, the body trigger, the current and the longest learned run, and names a sustained rise in the event log and the plots.

## 4. Order of the work

1. `monitor_learned_set`: cluster statistics on the exact and the hybrid path. `impact_rule`: lines and run counter, free of ESP-IDF calls.
2. Host test `tests/impact_rule_test.cpp`: lines against `rules.fit_channel` and a window replay against `rules.replay` on fixtures (section 5).
3. `monitor.cpp`: lines, run counter, sustained-rise start and end, EVENT flag, band hold, fixed mode, saved band layout 2.
4. Settings, presets, settings format 5, shell, setup field, frames.
5. `scripts/check.ps1` and `scripts/check_setup.ps1`, independent review, board run: `trigger learn 10m`, 30 min quiet without an event, switch the rule off and on by shell, restart keeps the setting.

## 5. Host test

`tests/impact_rule_fixture.py` writes `tests/fixtures/impact_rule.txt` from the study code (`rules.py`, `datasets.py`). Window values are rounded to `float32` before the Python replay, and `q` is the `float32` value of the setting, so that both sides start from the same numbers. The fixture holds:

- Learned sets with the lines `rules.fit_channel` gives for them, for RMS, peak and kurtosis, with and without an active cluster.
- Window rows and the event starts of `rules.replay` for the rules `stage_a`, `cluster_z4_run_v2`, the same with `z` = 3, and `q999_k10`, on synthetic cases of the study (regular and jittered impacts, a load step for the sustained rise) and on the bench knock recording of 2026-12-16.

`tests/test_impact_rule_events.py` runs the Python model of `events.py` over the same file.

`tests/impact_rule_test.cpp` computes the lines with the firmware code (`learned_set::Snapshot`, `impact::fit`) and replays the rows with the firmware's run counter. The replay loop itself is a copy of `rules.replay` in the test, not `monitor.cpp`, which needs FreeRTOS. The test checks:

- Lines within a relative 1e-4 of the fixture.
- The same event starts: window and whether it was a sustained rise. The channel may differ, because the firmware picks the channel by distance in spreads and the replay by ratio to the trigger.

`monitor.cpp` itself is checked by review and on the board.

## 6. Status and board check of 2026-12-19

Done: steps 1 to 4 of section 4, and the checks of step 5. `scripts/check.ps1` and `scripts/check_setup.ps1` (15 host tests) pass, as do the setup page tests (`node tests/test_xyz_setup.mjs` 26 of 26, `tests/test_xyz_setup_transport.mjs` 21, `tests/test_xyz_live_events.mjs` 13) and the Python tests of `capture_xyz`, `events` and the setup contract (69). `tests/impact_rule_test.cpp` matches all 18 learned sets and all 20 replays of the fixture. An independent review found no bug; its four risks led to band layout 2, the rescan that keeps learned runs and the stricter channel choice of a sustained rise.

Board, XIAO ESP32S3 on the bench without a vibration source, firmware `2fdc541`, then `44ff4ed`:

| Check | Result |
| --- | --- |
| Settings format 4 of the previous firmware after the update | Read, `stored.boot` slots, rule B off (`z` 0), revision kept |
| `preset machine`, `trigger learn 10m`, `acquisition start` | Rule B on with `z` 4, armed after 600 windows, 0 late bands |
| 30 min armed and quiet | 0 events, 0 FIFO, SPI, tag or block errors, 13 % of core 1, 184 KB free internal heap |
| `trigger impact off`, `1`, `9`, `4` | Off starts learning anew with stage A; 1 and 9 are refused (`use 0 (off) or 2 to 8 sigma`); 4 turns the rule on and learns anew |
| Restart (flash of `44ff4ed`) | `z` 4 and the learning time kept, revision 124; the layout 2 band was restored and armed at once at the next capture |

Not checked on the board: the quiet bench forms no impact cluster, so all channels kept the stage A lines and no sustained rise could occur. The cluster lines, a sustained-rise event and the knock check of the study (section 10, acceptance) need a person and an impact or vibration source at the sensor. `events.py check` and the XYZ Live view model rule B since 2026-12-22, tested with the reference fixture and synthetic frames only: no recording of a node with a learned impact cluster exists yet.
