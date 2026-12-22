# Review: detection architecture report

[Detection architecture](../firmware/detection-architecture.md) · [Research brief](detection-architecture-brief.md) · [Interval mode](../firmware/intervallbetrieb-und-betriebsarten.md) · [Baseline v2 design](../firmware/baseline-v2-design.md) · [Competitor analysis](competitor-analysis-sensor-node.md) · [Project TODO](../../TODO.md)

**Status: review of 2026-12-18. Its recommendation was adopted on 2026-12-21** as option A with remote maintenance ([decision](../firmware/detection-architecture.md#the-decision-of-2026-12-21)). The text below is unchanged since the review.

An earlier report proposed how node, gateway and server should share fault detection. This page checks its numbers, names what the move to interval mode made outdated, and recommends what to decide. It was written separately from the author of the report.

**Subject:** commit `82de94a` on the detection architecture branch (2026-12-11), read in its own worktree. The branch:

- adds the report `docs/research/detection-architecture-report.md` and a pilot plan `docs/superpowers/plans/2026-12-11-detection-architecture-pilot.md`,
- adds `scripts/research/data_budget.py`, `scripts/research/architecture_replay.py`, `tests/test_data_budget.py` and a budget figure,
- rewrites section 5 of the [problem page](../firmware/detection-architecture.md#5-open-questions).

These files are not in `main`, so this page names them by path instead of linking them.

**Evidence labels** on this page follow the report: **Measured** (rerun here), **Calculated** (arithmetic here), **Documented** (from a repository page), **To verify** (not settled).

## In short

- **The report is sound work and its numbers hold.** The calculator reproduces the problem page's [yearly table](../firmware/detection-architecture.md#43-one-sensor-for-a-year) exactly, all 11 tests pass, the bench replay reproduces every figure the report quotes, and the hand-checked annual, disk and queue sizes match. It answers all ten questions of the brief with evidence labels.
- **Its target has moved.** The report designs for **continuous** monitoring (16 h/day on a bogie, 24 h/day on a machine, 1 s features streamed over Wi-Fi to CAN Edge, the gateway owning operating state, health reference and envelope diagnosis). On 2026-12-18 the application agreed with Herr Kabelitz became **interval mode on a machine's bearing housing**: measure every 10 min to 1 h, sleep, read speed and load on the node itself, diagnose bearings on the node, send over LoRa or Wi-Fi. [Interval mode](../firmware/intervallbetrieb-und-betriebsarten.md)
- **So the yearly volume is no longer the binding budget.** In interval mode a node produces about **0.1–0.6 GB per year** ([calculated below](#41-yearly-data-volume)), 30–200 times below the report's 20 GB target. The limits that matter are **energy per cycle and radio airtime**, which the report does not cover.
- **Recommended decision:** adopt the report's principles (trigger = recording reason, fixed reference apart from the adaptive band, trigger-independent control clips, exact interval union, explicit gap records, versioned references) but **move diagnosis ownership to the node** for the machine product and keep CAN Edge as archive, approval and fleet layer. Keep the report's gateway-context, token-bucket and replay design as the **continuous and training profile** and for a later rail product. Budget interval mode in mAh and airtime, continuous mode in GB.

## 1. What was checked and how

| Check | Method | Result |
| --- | --- | --- |
| Calculator vs. [problem page table](../firmware/detection-architecture.md#43-one-sensor-for-a-year) | `python -B -m scripts.research.data_budget` in the report's worktree | All 20 cells match (21.30–642.25 GB today, 2.10–615.90 GB compact) |
| Control clips example (6/h, 2 + 2 s, 4 s every 10 min) | `--triggers-per-hour 6 --pre 2 --post 2 --control-seconds 4` | 38.23 GB today, 18.84 GB compact, as on the problem page |
| Interval-merge example (12, 15, 24 s, 10 + 10 s) | Unit test | [2, 34), 32 s |
| Tests | `python -m unittest tests.test_data_budget` with NumPy 1.21 (Anaconda) | 11 tests OK. Without NumPy, 3 tests fail on import, as the brief allows |
| Frame constants vs. current `main` | Imported the report's calculator against `main`'s `scripts/capture_xyz.py` | Unchanged: monitoring 1,013 B/s, RAW 60,700 B/s, spectrum set 25,065 B, band group 898 B |
| Bench replay | `python -m scripts.research.architecture_replay --recordings <main>/docs/lokal/aufnahmen`, 80 s | Every reported value reproduced: state limits 0.2894 / 0.1282 / 0.1000 m/s², episode hits 1/3, 3/3, 3/3, EWMA notice after 254 s, tone hit after 16 s with 13 windows, bucket 4/6/16.0 s and 48/112/15.2 s, cooldown 1/9/4.0 s, all compression ratios to 0.1 % |
| Annual sizing table | Recomputed by hand | Bogie 21.510 GB, machine 17.548 GB, link equivalents 39.19 / 43.90 GB, 68.5 / 54.8 MB per day, Pi 2.14 / 2.00 GB, server 13.77 / 12.28 GB: all match |
| Memory and queue figures | Recomputed | 148 KiB per 1 h nine-channel history, 1,808 KiB for four 24 h histories, 576 B reference payload, 1 MiB ≈ 17.3 s of RAW, 256 KiB ≈ 27 min of 160 B/s: all match |
| Brief acceptance criteria | Read against [brief, section 7](detection-architecture-brief.md#7-acceptance-criteria) | Met, with the link and freshness caveats in [section 3](#3-wrong-or-outdated-assumptions) |

The worktree was not modified: all runs used `-B` and `PYTHONDONTWRITEBYTECODE`, the replay read the recordings in place, and `git status` in the worktree stayed empty.

## 2. Verdict per recommended stage

The report's [implementation stages](#reference-the-reports-stages) are judged against the interval-mode target and the work already running on other branches.

| Stage | Report's content | Verdict | Why |
| --- | --- | --- | --- |
| 0 Reference ingest and calibration | Read-only CAN Edge decode of v2 band groups, per-type byte metering, tap fixture import | **Accept, rescoped** | Still needed: CAN Edge PR #3 at `f2f06ba` decodes only the v1 STATUS ([upstream review](../superpowers/plans/2026-12-04-sensor-node-latency-and-can-edge.md#upstream-review-2026-12-16)). Drop the TCP-rate reconciliation (closed on 2026-12-13, [measurement](../wifi-tcp.md#monitoring-rate-over-usb-and-tcp)). Add the cycle result frame (draft `0xE7`, 327 B, on the cycle result branch, commit `3cdabb0`) to the decoder scope, because it becomes the main product |
| 1 Budget, intervals and replay | Sample token bucket, exact interval union, 1 MiB PSRAM raw queue plus 256 KiB metadata, ACK and replay protocol | **Split** | Accept the interval union, gap records and stable keys (device, boot, acquisition epoch, index) now; they match F4 and the queue rules of the [XYZ setup plan](../superpowers/plans/2026-12-16-xyz-setup-und-fehlererkennung.md#fehlererkennung). Defer the PSRAM replay queue and ACK protocol: in interval mode PSRAM is lost in deep sleep, so waiting clips go to the 1.9 MB `storage` flash partition and are announced and fetched ([data tiers](../firmware/intervallbetrieb-und-betriebsarten.md#6-data-tiers-and-transmission)). The token bucket stays for continuous and training mode |
| 2 Context and health | Gateway-owned operating state with TTL, gateway-owned fixed reference and EWMA, short node fallback histories | **Revise** | For the machine product the node reads speed (J3) and load (J2) itself, so state needs no gateway message. The fixed reference lives on the node (D2 on the health reference branch, commit `3ebf584`, [interval mode, section 5](../firmware/intervallbetrieb-und-betriebsarten.md#5-learning)). Keep the report's rules: explicit approval, versioning, audit trail, rollback, freezing learning in unknown or transition windows, EWMA with dwell, CUSUM as challenger. CAN Edge archives reference versions and shows approvals. Gateway state messages remain the design for rail |
| 3 Shadow energy and diagnostic keys | 4–6 band energies, reuse of Welch, envelope and order tracking on the gateway | **Accept bands, revise envelope** | Band energies are under way (`research/band-energy-shadow` and the D3 band values branch, commit `9368625`). The band edges differ, see [section 3](#3-wrong-or-outdated-assumptions). Envelope and order analysis move to the node: interval mode has no real-time limit, and D4 runs there (envelope branch, commit `51c4616`) |
| 4 Pilot archive and tuning | Meter ingest against 25 GB (bogie) and 20 GB (machine) per sensor-year, retention ageing | **Revise** | The GB targets fit continuous and training mode only. For interval mode, set an energy budget (mAh per day) and an airtime budget per link instead, see [section 4](#4-budgets-for-interval-mode). The retention table stays useful for CAN Edge |

**Report's architecture table (tiers 1–4):** accept tiers 1 and 3 as written for continuous mode. Tier 2 (control clips independent of triggers) is right in both modes; in interval mode a control clip is a reduced envelope clip or a stored full clip, not a 10 kHz stream. Tier 4 changes owner: the node diagnoses, CAN Edge corroborates with context it has and the node lacks (route position for rail, process data from a PLC) and keeps long-term history.

**Alternatives table:** the report rejects a "fully autonomous per-state node with long histories" because four 24 h histories compete with replay PSRAM. That argument does not carry over to interval mode: learning there uses cycle results, a few hundred bytes each, not 1 s windows, and there is no PSRAM replay queue.

## 3. Wrong or outdated assumptions

| # | Report assumes | Current state in `main` | Effect |
| --- | --- | --- | --- |
| 1 | Continuous operation is the target, 16 h/day bogie and 24 h/day machine | Interval mode on a machine is the target; continuous stays for bench and training runs (2026-12-18). [Interval mode](../firmware/intervallbetrieb-und-betriebsarten.md#2-operating-modes) | Volume budget, queue design and stage order change, see [sections 2](#2-verdict-per-recommended-stage) and [4](#4-budgets-for-interval-mode) |
| 2 | The node cannot know the operating state; the gateway sends it | The V1 carrier has a speed input (J3) and a load port (J2) on the node. [Interval mode, section 1](../firmware/intervallbetrieb-und-betriebsarten.md#1-requirements) | Gateway-to-node state protocol is not needed for the machine product |
| 3 | Envelope and order tracking run on the gateway | Bearing diagnosis runs on the node, from PSRAM without time pressure; D4 envelope is implemented on a branch. [Measurement cycle](../firmware/intervallbetrieb-und-betriebsarten.md#3-the-measurement-cycle) | Stage 3 scope moves to firmware |
| 4 | Raw data is 10 kHz XYZ at 60 kB/s | Interval clips are native 26.667 kHz (160 kB/s, 1.6 MB per 10 s), or a demodulated one-axis envelope at about 2 kHz (4–12 kB) | A raw second costs 2.7 times more; the reduced clip costs about 1/40 |
| 5 | Replay queue in PSRAM (1.25 MiB) | PSRAM is lost in deep sleep; waiting clips go to the `storage` flash partition (1.9 MB) | One full clip slot; flash wear and write time need a check |
| 6 | 2.25 MB PSRAM free | The hybrid learned set is merged, about 5 MB are free; the cycle processor on the cycle result branch, commit `3cdabb0`, allocates about 890 kB and a 30 s XYZ capture about 4.8 MB | Memory plan has to be redone for interval capture, not for a queue |
| 7 | The 14.1 KiB/s TCP rate is unreconciled | Closed on 2026-12-13: monitoring sends 1,020 B/s over TCP; the run contained event raw data or a full-rate stretch. [Measurement](../wifi-tcp.md#monitoring-rate-over-usb-and-tcp) | The report's open risk and its rewrite of problem-page question 12 are stale |
| 8 | CAN Edge PR #3 could not be verified | Verified on 2026-12-16: `f2f06ba`, v1 STATUS only, v2 band frames skipped | Stage 0 premise confirmed |
| 9 | Links are Wi-Fi/TCP only | The node has LoRa (SX1262) hardware; interval mode plans LoRa for status and small products | No airtime or duty-cycle budget in the report |
| 10 | Compact seconds cost 160 B/s | The report's own measurement of on-change band groups plus STATS gives about 205 B/s | **Calculated:** +0.95 GB/year at 16 h/day, +1.42 GB at 24 h/day; still inside the 25 / 20 GB targets |
| 11 | Machine bands 10–100, 100–500, 500–1800, 1800–4000 Hz | D3 in the [XYZ setup plan](../superpowers/plans/2026-12-16-xyz-setup-und-fehlererkennung.md#fehlererkennung) starts with 10–200, 200–1,000, 1,000–2,400, 2,400–4,500 Hz | Pick one set before band values reach the cycle result |
| 12 | Gateway configuration over an opt-in authenticated session on the ESP link | The XYZ setup plan keeps CAN Edge a read-only client on port 5001; configuration goes through the JSON setup protocol (`describe`, `read`, `validate`, `apply`) on `feature/xyz-setup`; a separate versioned channel is planned only for replay ACKs | Same spirit, but configuration has another owner; do not design a second write path |
| 13 | The limiter comparison on the 2026-12-04 tap recording (10 starts in 300 s) represents trigger load | Stage A fails the knock check: 14 events in 2 min of hand knocks, about 420 per hour. [Known limit](../firmware/baseline-v2-design.md#known-limit-recurring-impacts-of-varying-strength) | Any bucket saturates on recurring impacts and then spends its raw allowance on the same knock. The budget protects the link; only the threshold work (stage A threshold branch, commit `0e28c78`) fixes the cause |
| 14 | Rail bogie is a primary sizing case | Rail is a training-run use for now; the [competitor analysis](competitor-analysis-sensor-node.md#41-differentiators-to-build-on) positions the node on machines with speed and load inputs | The rail sections (1, 3) stay valid as a later profile, not as the first pilot |

**Merge risk.** The branch is 22 commits behind `main`. It rewrites section 5 of the [problem page](../firmware/detection-architecture.md#5-open-questions), which `main` changed after the branch point (question 12 closed). Its rewrite also turns open questions into answers that this review revises. Merge the report, the calculator, the tests, the figure and the pilot plan as a research record; do not merge the problem-page rewrite as it is.

## 4. Budgets for interval mode

### 4.1 Yearly data volume

**Calculated** with the report's calculator (`--hours-per-day 24 --compact-bps 0.545 --pre 0 --post 10 --raw-factor 2.66667`) and checked by hand. One node, 365 days, a cycle every 10 min (52,560 cycles), the 327-byte draft cycle result per cycle, full native 10 s clips (1.6 MB) on suspicion.

| Product | Per year |
| --- | ---: |
| Cycle results, 327 B every 10 min | 17 MB |
| LoRa status, 45 B every 10 min | 2.4 MB |
| Full raw clip once a week | 83 MB |
| Full raw clip once a day | 584 MB |
| Reduced envelope clip, 12 kB once a day | 4.4 MB |
| **Total, weekly full clip** | **about 0.1 GB** |
| **Total, daily full clip** | **about 0.6 GB** |

For comparison, today's continuous monitoring stream alone is 32 GB per year at 24 h/day. Interval mode needs no volume budget; CAN Edge retention for it is trivial. The competitors in the [survey](competitor-analysis-sensor-node.md#21-wireless-condition-monitoring-nodes) work in the same range: KPIs every 1–8 h and a waveform daily or weekly.

### 4.2 LoRa airtime

**Calculated** with Semtech's LoRa time-on-air formula (125 kHz, coding rate 4/5, 8-symbol preamble, explicit header, CRC, low-data-rate optimisation at SF11 and SF12).

| Payload | SF7 | SF9 | SF10 | SF12 |
| --- | ---: | ---: | ---: | ---: |
| 45 B status | 0.09 s | 0.31 s | 0.58 s | 2.1 s |
| 222 B fragment | 0.35 s | 1.1 s | 2.0 s | 8.0 s |
| 327 B cycle result (two fragments) | about 0.5 s | about 1.6 s | about 2.9 s | about 11.5 s |
| 12 kB reduced clip (56 fragments) | 20 s | 62 s | 1.9 min | 7.5 min |
| 1.6 MB full clip (7,208 fragments) | 42 min | 2.2 h | 4.0 h | 16 h |

- The interval page's 0.37 s for 222 bytes at SF7 matches within 10 %.
- **Correction:** the page says SF12 costs "about 8 times more". Per 222-byte fragment it is about **23 times** SF7 (8.0 s against 0.35 s). Energy per fragment scales the same way.
- The page's 75 mAh for a full clip over LoRa implies about 100 mA average for radio and ESP over 45 min. Either way a full clip over LoRa is not practical; it belongs to Wi-Fi or USB, as the page already says.
- **To verify:** "LoRa without a duty-cycle limit" needs its basis. If the node used a 1 % duty-cycle sub-band, it could send 6 s of airtime per 10-minute cycle at most: the status and the cycle result fit at SF7 to SF9, a 12 kB reduced clip needs 20 s at SF7 and would have to be spread over several cycles. If LoRaWAN were used, its payload limits per data rate would cap the fragment size well below 222 B at SF12.

### 4.3 Energy

**Documented** on the [interval page](../firmware/intervallbetrieb-und-betriebsarten.md#7-energy-low-battery-and-remaining-time) and rechecked arithmetically: a cycle costs about 0.32 mAh (10 s measuring at 65 mA, 2 s computing, 3 s Wi-Fi at 120 mA). The page gives about 2 mA average at 10 min and 0.35 mA at 1 h, or roughly 5 months and over 2 years on 7 Ah. With the upper sleep current of 50 µA the recheck gives 0.37 mA at 1 h, 4.8 months and 2.2 years. These are estimates; nothing is measured yet.

In interval mode the report's raw-second budget becomes a budget of **clips per week per node**, set by energy:

- A 12 kB reduced clip over LoRa at SF7 costs about as much as one extra cycle.
- A full clip over Wi-Fi costs about 0.4 mAh plus the connection.

## 5. Open questions

### For the project owner

1. **Is continuous field monitoring still a product goal**, for example on a bogie, or only training runs and bench work? The answer decides whether the report's stages 1 and 2 (token bucket, PSRAM replay queue, gateway state messages, ACK protocol) are built now or parked.
2. **Raw-data policy in interval mode:** how many full clips per node and week are acceptable, and is a reduced envelope clip over LoRa wanted at all, or only status and cycle result?
3. **Band set:** the D3 bands or the report's machine bands ([assumption 11](#3-wrong-or-outdated-assumptions))?
4. **Who approves a health reference**, and where: a shell or setup-page command on the node, or a button in CAN Edge that the node then applies?
5. **Branch of the report:** merge the report, calculator, tests and pilot plan as a research record with a status note pointing here, without the problem-page rewrite? The pilot plan overlaps with the [XYZ setup plan](../superpowers/plans/2026-12-16-xyz-setup-und-fehlererkennung.md) and the [CAN Edge plan](../superpowers/plans/2026-12-04-sensor-node-latency-and-can-edge.md); it should not become a third task list.
6. **Retention on CAN Edge:** take over the report's table (30 days seconds, 12 months minutes, 1 year events on the server) for continuous and training data?

### For Herr Kabelitz

These extend the list in [interval mode, section 11](../firmware/intervallbetrieb-und-betriebsarten.md#11-open-points).

1. **Radio:** which LoRa setup is planned (private point-to-point or LoRaWAN, region, gateway location), and what is the basis for operating without a duty-cycle limit? Is Wi-Fi reachable at the machine for clip fetches?
2. **Expected result:** what must the customer see per cycle (traffic light, bearing fault type, trend, remaining life), and is a detection delay of up to one interval acceptable?
3. **Raw data use:** who analyses full clips, how often, and must they be kept for a contractual period?
4. **Operating pattern:** does the machine run at steady speed for at least the 10 s measuring window, and how often does it change load or speed? This sets the state classes and the share of cycles that are skipped.
5. **Bearing data:** are bearing geometry and pulses per revolution known for each measuring point, so the node can compute fault frequencies?
6. **Reference approval:** who on the customer side confirms that a learning phase was healthy, and after which maintenance actions must learning restart?

## 6. Recommended decision

**Decide for a node-autonomous diagnosis with CAN Edge as archive, approval and fleet layer (option A of the [problem page](../firmware/detection-architecture.md#32-where-state-lives), extended), with two operating profiles:**

| | Interval mode (product) | Continuous and training mode |
| --- | --- | --- |
| Diagnosis | On the node: features, bands, envelope, bearing orders, verdict in the cycle result | Same code, shadow cycles; stage A trigger for raw capture |
| Operating state | From the node's own speed and load inputs | Same; for rail later from the gateway with TTL, as in the report |
| Health reference | On the node, approved and versioned; CAN Edge archives versions | Same |
| Raw data | On suspicion: repeat, store in flash, announce, fetch over Wi-Fi or USB; reduced clips as control clips | Exact interval union, token bucket, gap records, as in the report |
| Budget | Energy (mAh per day) and airtime per link | GB per sensor-year: the report's 25 / 20 GB targets |
| Link to CAN Edge | Cycle result and status over LoRa or Wi-Fi | Today's frames over TCP, port 5001 read-only |

This keeps everything the report got right and moves only ownership and budget unit. It also matches the strongest differentiator the [competitor analysis](competitor-analysis-sensor-node.md#24-what-the-survey-shows) found: on-node baselines with speed and load inputs and no vendor cloud.

### Next three work packages

1. **Cycle result as the common contract, decoded on CAN Edge.** Merge the cycle result branch, commit `3cdabb0` (cycle frame `0xE7`, processing core on the PC, replay tool, golden test), then add the cycle result and the v2 band group to the CAN Edge ESP decoder (report stage 0, rescoped). **Done when** a golden recording replays bit-exact on the PC, the device produces the same cycle result, and CAN Edge stores it from a fixture. [Order, steps 1–2](../firmware/intervallbetrieb-und-betriebsarten.md#10-order)
2. **Raw-data and budget specification for both profiles.** Write the clip policy (suspicion, repeat, flash slot, announce, fetch; reduced envelope clip; continuous-mode interval union and token bucket with gap records, mirrored in `events.py`). Extend `data_budget.py` with an interval model: cycles per day, status and cycle-result bytes, clips per week at native rate, LoRa airtime per spreading factor and mAh per day. **Done when** its tests reproduce [interval mode, sections 6 and 7](../firmware/intervallbetrieb-und-betriebsarten.md#6-data-tiers-and-transmission) and the tables in [section 4](#4-budgets-for-interval-mode) of this page, and the SF12 factor and duty-cycle basis are settled.
3. **Health reference, bands and envelope into the cycle result.** Integrate D2, D3 and D4 from their branches behind the cycle processor, with one band set and the report's approval, versioning and freeze rules. Validate on training recordings with shadow cycles. **Done when** the A3 comparison of the [XYZ setup plan](../superpowers/plans/2026-12-16-xyz-setup-und-fehlererkennung.md) shows each method's hits and false notices on held-out runs, and PSRAM and core load in interval capture are measured.

## Reference: the report's stages

As written in the report, for comparison with [section 2](#2-verdict-per-recommended-stage):

| Stage | Node cost (report) | Acceptance (report, shortened) |
| --- | --- | --- |
| 0 Reference ingest and calibration | None | Import the tap fixture (10 events, 524,000 samples); decode v2 groups with legacy clients working; classify TCP bytes by type |
| 1 Budget, intervals and replay | 1.25 MiB PSRAM, up to 8 KiB internal | Overlap, fragmentation, exact IDs; outage, duplicate ACK, storm, depletion, STOP/START and reboot cases |
| 2 Context and health | About 148 KiB per extra short history; reference cache under 4 KiB | Boundary, stale and reconnect cases; adoption leaves the approved reference intact |
| 3 Shadow energy and diagnostic keys | Under 1 KiB when reusing Welch | DSP against NumPy; lead and coverage on held-out runs |
| 4 Pilot archive and tuning | None | Ingest against 25 / 20 GB per year; retention ageing; false-alert and drift metrics against stage A |

This is condition monitoring and diagnosis, not a safety function.
