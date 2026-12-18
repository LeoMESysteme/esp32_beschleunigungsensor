# Stage A thresholds for recurring impacts

## In short

Build an opt-in pilot with the existing 99th percentile and an extra upper margin of twice the distance from Q80 to Q95. Apply the extra margin per channel when Q80 is more than six robust spreads above the median. The replay reduced the real knock-check starts from **14 to 4**, with **all 10 isolated taps detected** in their original 100 ms chunks and **zero unlabelled starts** across 2.86 h of quiet exposure.

The pilot still falls short of zero starts during recurring knocks. On the held-out synthetic runs, it produced 3 starts across 117 armed knocks. A 6.4 m/s² synthetic pulse that Stage A detected in all three trials went undetected after the pilot had learned recurring knocks. The bench decision should weigh that sensitivity loss against the reduction in repeated starts.

## Rules and choice

For each channel, let `center` be the median, `spread` be 1.4826 × MAD, and `hi` be Qq. The pilot uses the same float32 linear quantiles as the reference model.

```text
width = Q95 − Q80 if Q80 − center > 6 × spread, otherwise 0
upper margin = 3 × spread + gain × width
trigger = max(hi + upper margin, floor)
release = max(hi + 0.5 × upper margin, 0.8 × floor)
```

The gate looks for an elevated group of windows on each channel. A few isolated outliers can raise Q99 while leaving Q80 near the center, so they contribute no extra margin. The gate measures amplitude distribution and can also activate on non-periodic vibration with a sufficiently elevated group of windows. The drop side uses the original global spread and the configured complementary quantile. The tail candidates at q = 0.99 therefore keep the original drop formula and quantile.

| Rule | Upper quantile | Tail gain | Gate and width |
| --- | ---: | ---: | --- |
| Stage A | 99% | 0 | — |
| Q99.9 | 99.9% | 0 | — |
| Tail ×1 | 99% | 1 | Q80 − center > 6 × spread, width Q95 − Q80 |
| **Tail ×2** | **99%** | **2** | **Same gate and width** |
| Tail ×4 | 99% | 4 | Same gate and width |
| Q99.9 + Tail ×2 | 99.9% | 2 | Same gate and width |

| Partition | Recordings and use |
| --- | --- |
| Calibration | `stage3-quiet60-20261204.xyz` for clean exposure and as the synthetic background with seeds 21–23. `v2a-quiet-70min.xyz` for the quiet false-start check. |
| Confirmation | `abnahme-a-fensterprobe-20261216-134700.xyz` for a second clean capture and synthetic seeds 51–53. `prov-quiet-default-120min.xyz` for long quiet exposure. `abnahme-a-klopfen-20261216-135050.xyz` for real recurring knocks. `stage3-tap-20261204.xyz` for real isolated taps. |
| Additional checks | The other two bench probes and the `field-*` and `v2a-*` runs below. |

The selection uses the calibration recordings and seeds. A candidate must preserve the baseline's total quiet synthetic single hits and incur no extra quiet false starts. The ranking then favors fewer recurring starts, more single hits after knock learning, lower tail gain and finally the original quantile. Tail ×2, Tail ×4 and Q99.9 + Tail ×2 all had zero calibration recurring starts and detected the same isolated pulses. Tail ×2 won the tie. The result on real knocks was already known for current Stage A from the acceptance test. The candidate results on that recording did not enter the ranking. The confirmation background and bench knock trace are distinct captures from the same bench session.

## Real replays

`events.py check` reproduced **14 starts, 14 ends, 13 fast starts, one window start and zero ambiguous decisions** across 256 verified band groups. The independent replay with the current rule recovered the same 14 start indices. It uses recorded STATS for the window decisions, full-rate RAW and the project FIR for 100 ms peaks against the previous window's mean, and the band timing and learning from `events.Band`. The real knock run used 120 s of learning and continuous mode with a 3,600-window horizon. The first armed fast chunk was at 122 s. The replay processes each chunk before the band update for its enclosing window and holds the band during an event.

| Rule | Real knock starts after learning (fast / window) | All isolated taps | Three weakest taps | Tap delay, min / median / max |
| --- | ---: | ---: | ---: | --- |
| Stage A | 14 (13 / 1) | 10/10 | 3/3 | 0 / 0 / 0 ms |
| Q99.9 | 6 (2 / 4) | 9/10 | 2/3 | 0 / 0 / 900 ms |
| Tail ×1 | 4 (1 / 3) | 10/10 | 3/3 | 0 / 0 / 0 ms |
| **Tail ×2** | **4 (0 / 4)** | **10/10** | **3/3** | **0 / 0 / 0 ms** |
| Tail ×4 | 4 (0 / 4) | 10/10 | 3/3 | 0 / 0 / 0 ms |
| Q99.9 + Tail ×2 | 1 (0 / 1) | 9/10 | 2/3 | 0 / 0 / 900 ms |

Tail ×2 still starts on X kurtosis at 123 s and Y RMS at 168, 171 and 176 s (window start indices). Tail ×4 also starts four times, on Y RMS each time. The combined rule leaves only the Y RMS start at 176 s and loses the 0.579 m/s² real tap. It delays the 0.705 m/s² real tap by 0.9 s. These results argue against raising the quantile across every channel as the default response to the remaining window starts.

The older tap run gets 60 s of new Stage A learning. The three weakest marks are the three smallest recorded fast peaks, 0.569, 0.579 and 0.705 m/s². Tap delay is relative to the **end of the old detector's triggering chunk**, with a matching interval from 0.1 s before to 1 s after that mark. A zero means the same decision chunk as the old detector. The contact times and absolute firmware latency are unknown. All candidates had zero unmatched tap-run starts.

| Rule | Stage 3 quiet, 28 s | Stage A quiet, 3,614 s | Bench probe, 28 s | Provisional quiet, 6,623 s |
| --- | ---: | ---: | ---: | ---: |
| Stage A | 0 / 0.00 | 0 / 0.00 | 0 / 0.00 | 0 / 0.00 |
| Q99.9 | 0 / 0.00 | 0 / 0.00 | 0 / 0.00 | 0 / 0.00 |
| Tail ×1 | 0 / 0.00 | 0 / 0.00 | 0 / 0.00 | 0 / 0.00 |
| **Tail ×2** | **0 / 0.00** | **0 / 0.00** | **0 / 0.00** | **0 / 0.00** |
| Tail ×4 | 0 / 0.00 | 0 / 0.00 | 0 / 0.00 | 0 / 0.00 |
| Q99.9 + Tail ×2 | 0 / 0.00 | 0 / 0.00 | 0 / 0.00 | 0 / 0.00 |

Cells show unlabelled starts / starts per hour, using complete seconds after arming. On the two long monitoring captures, STATS extrema and the previous mean give the maximum fast-path peak across each second. That recovers whether any chunk crossed the old band within that second. The crossing time within the second and a max-length end can only be approximated there. The two known shocks in the 120 min run are counted separately. All rules recovered both starts, and the 1.5 s interval from each stored mark was excluded from quiet exposure. The short runs contribute only 28 s each and the observed zero rates apply to these captures.

## Synthetic replays

The synthetic signal adds a 60 ms damped 1,150 Hz burst with 12 ms exponential decay to tiled, measured 10 kHz quiet data after FIR resampling. The first quiet second is excluded. Recurring bursts have 2.2 m/s² median nominal X amplitude, log-normal force with σ = 0.45, coupling ratios 1 / 0.7 / 0.85 and axis-wise log-normal coupling variation with σ = 0.16. The realized amplitude coefficients of variation are 42–59% across axes and seeds, within the bench's 33–65% range. Each seed fixes a phase within the window and places a burst every 3 s. There are 40 bursts during 120 s of learning, one in the arming transition and 39 during armed exposure. Results use complete window/chunk decisions, exclude processing and transport time, and match at most one start per onset within 1.09 s.

| Rule | Calibration starts, seeds 21 / 22 / 23 | Confirmation starts, seeds 51 / 52 / 53 | Confirmation matches / unmatched starts | Confirmation delay range |
| --- | --- | --- | --- | --- |
| Stage A | 3 / 2 / 2 | 6 / 4 / 8 | 16 / 2 | 16–616 ms |
| Q99.9 | 3 / 2 / 1 | 2 / 1 / 0 | 3 / 0 | 16–35 ms |
| Tail ×1 | 0 / 0 / 1 | 1 / 2 / 3 | 6 / 0 | 16–44 ms |
| **Tail ×2** | **0 / 0 / 0** | **1 / 2 / 0** | **3 / 0** | **16–35 ms** |
| Tail ×4 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 | — |
| Q99.9 + Tail ×2 | 0 / 0 / 0 | 1 / 0 / 0 | 1 / 0 | 616 ms |

The isolated-pulse trial uses three injections per size, 9 s apart, with onsets at 21, 287 and 954 ms within their respective seconds. Each size starts a new replay. The X input peak is the stated amplitude, with Y and Z at 0.7 and 0.85 of X. The quiet condition learns for 120 s on clean noise. The second condition learns 40 recurring bursts on the same noise and then receives only the three isolated pulses. It measures masking by the learned band when those pulses no longer coincide with a recurring knock. Results below use the confirmation background and seed 51 for knock learning.

| Rule | Hits out of 3 after quiet learning at 0.1 / 0.2 / 0.4 / 0.8 / 1.6 m/s² | Hits out of 3 after knock learning at 0.8 / 1.6 / 3.2 / 6.4 / 12.8 m/s² |
| --- | --- | --- |
| Stage A | 0 / 0 / 3 / 3 / 3 | 0 / 0 / 0 / 3 / 3 |
| Q99.9 | 0 / 0 / 3 / 3 / 3 | 0 / 0 / 0 / 3 / 3 |
| Tail ×1 | 0 / 0 / 3 / 3 / 3 | 0 / 0 / 0 / 0 / 3 |
| **Tail ×2** | **0 / 0 / 3 / 3 / 3** | **0 / 0 / 0 / 0 / 3** |
| Tail ×4 | 0 / 0 / 3 / 3 / 3 | 0 / 0 / 0 / 0 / 3 |
| Q99.9 + Tail ×2 | 0 / 0 / 3 / 3 / 3 | 0 / 0 / 0 / 0 / 3 |

For all rules, the 0.4 m/s² hits came after 46–979 ms (median 713 ms). The 0.8 and 1.6 m/s² hits after quiet learning took 13–79 ms (median 46 ms). Every detected pulse after knock learning took 13–79 ms (median 46 ms). There were zero unmatched starts in the single-impact trials. In calibration, Tail ×1 still detected 3/3 at 6.4 m/s² after knock learning. The confirmation result gives the smaller margin no demonstrated sensitivity advantage at that size.

### Additional captures

| Check | Starts per candidate | Scope |
| --- | ---: | --- |
| `abnahme-a-fensterprobe-20261216-134832.xyz` | 0 | Full RAW |
| `abnahme-a-probe-20261216-134139.xyz` | 2 | Full RAW |
| `field-learn-20261211.xyz` / `field-restore-20261211.xyz` | 1 / 2 | Monitoring STATS. The restored band starts with the stored statistics and no tail width until new learning supplies it. |
| `v2a-final-20261211.xyz` / `v2a-final4-20261211.xyz` / `v2a-learn30.xyz` | 1 / 1 / 0 | Monitoring STATS |
| `v2a-final2-20261211.xyz` / `v2a-final3-20261211.xyz` | — | The recording starts with prior learned values absent from the capture. |

These are whole-capture counts. Some runs contain deliberately applied disturbances, and absence of independent contact labels limits the analysis to starts. The restored-band replay is a compatibility check on an old recording. A pilot that promises repeatable thresholds across restart needs the persisted tail information described below.

## Firmware pilot

| Area | Proposed change |
| --- | --- |
| Band task and `monitor.cpp` | Compute Q80 and Q95 from the same snapshot used for Q99. In the exact path, select both before converting the scratch data to absolute deviations for MAD. In the hybrid path, reuse the existing weighted-rank search. Carry the gated width through the band result and switch it atomically with the rest of the band. Add `2 × width` to the rise margin used by both window and fast peak triggers. Use half the total rise margin for release. Apply the current drop margin separately. The existing band-hold timing applies to the width. |
| Settings and persistence | Add a boolean `monitor.upper_tail`, default false, with `trigger upper_tail on\|off` and setup read/validate/save support. Use gain 2, Q80/Q95 and gate 6 as the first pilot's firmware constants. Run the pilot at `trigger quantile 99` and `trigger k 3`. Relearn when the mode changes to avoid reusing history admitted under different release lines. Version the saved band to record the mode and one width per channel. When the enabled mode has only an older saved band, start a fresh learn. |
| STATUS | Use the spare state bit 7 in the 48-byte band header to signal the pilot rule. Use one reserved float at offset 48 in the 60-byte channel body for the applied width. The existing trigger and release fields continue to report the actual lines used. Update the frame builder, capture decoder, live view and protocol description together. Validate width and header state with a recorded fixture and an old reader. |
| `events.py` | Decode the setting and width, derive the quantiles from old exact sets or hybrid snapshots as appropriate, and compare the width and all thresholds with the device for every group. Teach the replay to restore the saved width. Keep the existing branch for recordings whose mode bit is clear. |

The calculated storage increment is **4 bytes/channel for the applied width** and **4 bytes/channel in each result or STATUS copy** that carries it. Each nine-channel array increases by 36 bytes. A persisted enabled band adds 36 bytes for the widths plus the setting and version metadata. No extra learned samples, histogram bins, or snapshot scratch are needed. Reuse the reserved STATUS bytes so the framed data rate stays the same.

At each recomputation the enabled pilot adds two quantile selections per channel. With nine channels and nominal recomputation every 10 accepted windows, that is 18 extra queries per job, or about 1.8 queries/s. That raises the four existing quantile queries to six per channel. The exact branch does two additional in-place rank selections with a suffix minimum for interpolation. The long-horizon branch does two additional searches over the existing exact tail and weighted bins. The critical-path work is one extra multiply-add per channel when refreshing the band. Both trigger loops use the resulting cached lines. These are operation counts. Measure the band-task time on core 0, late-band counts and capture continuity on the ESP32-S3 before enabling the pilot beyond the bench.

## Bench acceptance

- Repeat the three-second hand knock test with two minutes of learning and two minutes armed and with deliberately varied strength. Record full RAW, band STATUS and EVENTs. Require zero starts after learning to close the original acceptance item and inspect the X kurtosis and Y RMS channels if starts remain.
- Confirm repeatable weak taps after quiet learning and place sparse, reference-marked impacts between learned knocks. Record which sizes still trigger and delay from a contact reference. Compare the smallest acceptable pulse against current Stage A.
- Verify a long still-sensor run, then stop a steady vibration for five seconds and check for one drop event that ends. Check the transmitted width, actual thresholds and exact replay after saving, restarting and relearning.

## Reproduce

From the package worktree, use the project's NumPy environment and pass the read-only capture directory.

```powershell
python -B scripts/events.py check "<recordings>/abnahme-a-klopfen-20261216-135050.xyz"
python -B -m scripts.research.stage_a_threshold "<recordings>" --calibration-only
python -B -m scripts.research.stage_a_threshold "<recordings>"
python -B -m unittest discover -s tests
```

The [study runner](../../scripts/research/stage_a_threshold.py) emits the selection, individual counts, delay ranges and diagnostic results as JSON. The [regression tests](../../tests/test_stage_a_threshold.py) cover gating, upper trigger and release arithmetic, drop behavior, replay timing and impact matching. [Stage A specification](../firmware/baseline-v2-design.md#4-definitions) · [Earlier detection replay](detection-improvements.md#local-captures)
