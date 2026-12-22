# Brief: detection architecture for long-term monitoring

[Detection architecture](../firmware/detection-architecture.md) · [Event detection](../firmware/ereigniserkennung.md) · [Research report](detection-improvements.md) · [Project TODO](../../TODO.md)

**Status: historical brief of 2026-12-11, completed.** The report was written on a branch, [reviewed on 2026-12-18](detection-architecture-review.md), and the [architecture was decided on 2026-12-21](../firmware/detection-architecture.md#the-decision-of-2026-12-21).

This work brief asked for the analysis behind that decision: goal, context, constraints, questions and what to deliver. Read it to see what the report was asked to answer.

> [!NOTE] Facts that changed since
>
> - The hybrid learned set is in the firmware, and 5,074 KiB of PSRAM are free (2026-12-16).
> - The 14.1 KiB/s of section 3 is explained: monitoring without events sends about 1 KiB/s ([measurement](../wifi-tcp.md#monitoring-rate-over-usb-and-tcp)).
> - The target is [interval mode](../firmware/intervallbetrieb-und-betriebsarten.md) since 2026-12-18, not continuous monitoring.

**Hand over the draft concept alongside this brief.** It is not in the repository; ask the project owner for `langzeitmonitoring-konzept.md` (German). It proposes four tiers, an interval-merge rule, a Poisson data-volume model and rail specifics. Treat its numbers as its author's estimates. Its source links point to a GitHub mirror; use relative repository links instead.

## 1. Goal

Recommend an architecture for fault detection across **node** (XIAO ESP32-S3 with IIS3DWB), **gateway** (CAN Edge on a Raspberry Pi) and **server** that:

- detects faults and damage early and reliably, including slow drift and weak narrow-band faults,
- does not fire constantly on a running train and does not flood the server with raw data (target: well below 100 GB per sensor and year; propose a justified number),
- is configurable for machines, rail car body, bogie and, with a suitable sensor, axlebox,
- stays efficient on the node and works through network outages,
- can be built in stages from today's firmware.

The output is a decision basis with a recommended architecture, not firmware.

## 2. Context

Read these files in the repository:

| Topic | File |
| --- | --- |
| Problem statement and design space | [docs/firmware/detection-architecture.md](../firmware/detection-architecture.md) |
| Today's detection: nine channels, band, thresholds, events, raw ring | [docs/firmware/ereigniserkennung.md](../firmware/ereigniserkennung.md) |
| Baseline v2 specification, learning rules, health reference, open points | [docs/firmware/baseline-v2-design.md](../firmware/baseline-v2-design.md), sections 3, 5, 6, 9 and 11 |
| Presets for machine and rail, sensor limits, planned operating states | [docs/firmware/einsatzprofile.md](../firmware/einsatzprofile.md) |
| Research summary and the project's assessment | [docs/firmware/fehlererkennung-verbessern.md](../firmware/fehlererkennung-verbessern.md) |
| Full detection research with replays | [docs/research/detection-improvements.md](detection-improvements.md) |
| Hybrid learned set (newest hour exact, older hours as log-bin histograms, about 485 KiB PSRAM for nine channels instead of 3.3 MiB, both with scratch; being merged) | [docs/research/compact-learned-set.md](compact-learned-set.md) |
| Node concept: tiers, transport, send buffer, gateway side | [docs/firmware/sensorknoten-konzept.md](../firmware/sensorknoten-konzept.md) |
| Memory and CPU, open optimisations | [docs/firmware/optimierungen.md](../firmware/optimierungen.md) |
| Wi-Fi, TCP port 5001, no replay yet, measured memory | [docs/wifi-tcp.md](../wifi-tcp.md) |
| Frame format and sizes, band group | [docs/usb-schnittstellen.md](../usb-schnittstellen.md), section 4.1 |
| Latency, replay and CAN Edge plan | [docs/superpowers/plans/2026-12-04-sensor-node-latency-and-can-edge.md](../superpowers/plans/2026-12-04-sensor-node-latency-and-can-edge.md) |
| Backlog | [TODO.md](../../TODO.md) |
| Reference model of the event logic (bit-exact replay) | [scripts/events.py](../../scripts/events.py), tests in `tests/test_events.py` and `tests/test_band_v2.py` |
| Earlier research code to reuse | `scripts/research/` (`replay.py`, `detection.py`, `trends.py`, `rail_vivid.py`, `compact_learned_set.py`) |
| Sensor datasheet and application note (range, noise, FIFO) | [docs/referenz/pdf/](../referenz/quellen.md) |

**Gateway:** the CAN Edge input for the ESP frames is pull request `m.ziebura/can_edge#3` on the project's Forgejo server (https://ds1515.me-systeme.de), work in progress. Its decoder knows only the v1 baseline STATUS (flags 2), not the v2 band group (flags 4 and 8). CAN Edge is read-only towards devices today (GSV-32 convention).

**Recordings:** the bench recordings are in `docs/lokal/aufnahmen/` of the main checkout (`.xyz` files, read them with `scripts/capture_xyz.py`). This folder is not in Git; if a worktree lacks it, ask the project owner for the path. There is no vehicle recording yet. Public datasets used before are listed in the [research report](detection-improvements.md#data-sources-and-reproduction).

## 3. Constraints

- **Node:** ESP32-S3, 8 MB PSRAM (about 2.3 MB free today, about 3 MB more after the hybrid learned set), about 100 KB free internal RAM with Wi-Fi connected (largest block 62 KB). Core 1 is 13–22 % busy. Memory, not CPU, is the limit.
- **Signal:** IIS3DWB at 26.667 kHz, resampled to 10 kHz (alias-free to 4.5 kHz), 1 s windows, Welch spectrum 4096 points (2.44 Hz bins), only in the full profile today.
- **Link:** monitoring stream about 1,013 B/s (STATS plus band group); event raw data 60,700 B/s in RAW frames. A measured 14.1 KiB/s for monitoring over TCP is unexplained ([Wi-Fi page](../wifi-tcp.md#memory)); explain or flag it.
- **Raw ring:** 26 s at 10 kHz in PSRAM, an acquisition buffer, not a queue.
- **Gateway:** CAN Edge on a Raspberry Pi, InfluxDB, has vehicle bus or PLC context.
- **Project rules:** English documentation with relative Markdown links (the repository is an Obsidian vault), LF line endings, escape `|` in table cells as `\|`. ESP-IDF 6.0.2. Any change to the detection logic must stay replayable bit-exact in `scripts/events.py`. No secrets, keys or Wi-Fi credentials in files or output.
- **Safety:** condition monitoring and diagnosis only, not a safety function.

## 4. Research questions

Answer each with evidence: measured (replay), calculated or literature, and say which.

1. **State-aware baselines.** How should operating states (speed classes, idle and load) select bands and references? Hysteresis and grace time at transitions, behaviour with unknown or stale state, memory cost per state with the hybrid set.
2. **Trigger budgets.** Token bucket or similar per node: raw seconds per hour, burst size, what an event sends when the bucket is empty, how saturation is reported. Compare with simple rate limits on the replays.
3. **Normal rail impulses.** How to tell joints, switches, braking and curves from faults: on the node (duration, shape, axis pattern, speed) or on the gateway (position, recurrence across passes). Which features separate them, and with what false-alarm rate?
4. **Health reference and trends.** Fixed reference per state plus EWMA, CUSUM or a ratio. Approval and versioning, where it lives (node, gateway, both), and how it interacts with stage B adoption.
5. **Band energies and envelope.** Which bands per mount, how many channels the node can afford, what moves to the gateway (envelope spectrum, order tracking).
6. **Compression.** Of features (on-change plus checkpoint, quantisation, delta coding) and of raw data (delta plus Rice/Golomb, or FLAC-like). Measure the ratio on the recordings, do not assume one.
7. **Gateway protocol.** A versioned path from gateway to node for configuration, operating state (with timestamp and time to live) and clip requests, compatible with the GSV-32 framing. What the node does offline.
8. **Interval planner and queue.** Merging of trigger and control-clip ranges, priorities, IDs for deduplication, gap records, size of the PSRAM queue.
9. **Retention tiers.** How long seconds, minute aggregates, spectra, control clips and event clips are kept on the gateway and server, and the resulting volume per sensor and year.
10. **Validation metrics.** Recall per fault type, false alarms per operating hour, warning lead time, raw coverage of relevant windows, data loss, raw share, volume per vehicle and day, worst-case CPU, FIFO and network load. How to measure them without labelled vehicle data, and what data to collect first.

## 5. Required outputs

Work on your own branch and worktree, for example `research/detection-architecture`.

1. **Report** `docs/research/detection-architecture-report.md`: answers to section 4, a recommended architecture with stages (each with content, cost on the node and acceptance test), alternatives considered and why they lost, open risks. Follow the style of [detection-improvements.md](detection-improvements.md): "In short" first, evidence labels, sources.
2. **Data-budget calculator** `scripts/research/data_budget.py`: frame sizes from the format, monitoring and raw rates, the Poisson model, the exact interval union from a trigger log, control clips, compression factors as parameters, per-year output as a table. Command-line use and importable functions.
3. **Tests** `tests/test_data_budget.py`, runnable with `python -m unittest discover -s tests` and NumPy only. They must reproduce the table in [detection architecture, section 4.3](../firmware/detection-architecture.md#43-one-sensor-for-a-year) and the interval-merge example (triggers at 12, 15, 24 s, pre = post = 10 s gives [2, 34)).
4. **Prototype replays** of the proposed detectors (state-aware band, budget, health EWMA or CUSUM, band energies) on the recordings under `docs/lokal/aufnahmen/`, **read-only**. Put the code under `scripts/research/` and only aggregated results and figures under `docs/research/`. Never copy recordings into Git.
5. **Updates** to [detection architecture](../firmware/detection-architecture.md) (link to the report, answered questions) and one bullet under `## [Unreleased]` in `CHANGELOG.md`.

## 6. What not to do

- No changes to the firmware (`main/`), `scripts/events.py` or the frame format. If the recommendation needs them, write a separate implementation plan under `docs/superpowers/plans/` for review.
- No pushes to `main`, no merges, no edits outside your own worktree and branch. Other work goes on in this repository in parallel.
- No access to the board or COM ports; no long tests.
- Do not change `docs/lokal/` or the recordings.
- Do not copy the draft concept into the repository; cite it as a draft.
- No safety claims and no guaranteed detection rates from the small samples.

## 7. Acceptance criteria

- The report answers all ten questions, each with an evidence label, and gives one recommended architecture with stages and a data budget per sensor and year for a rail bogie and a machine.
- `python -m unittest discover -s tests` passes with NumPy only; the calculator reproduces section 4.3 of the problem page within rounding.
- Every replay result names the recording, the settings and the script command to reproduce it.
- All internal links are relative and resolve, including anchors. Documentation in English, LF line endings.
- No firmware change, no push, no files outside the agreed paths.
