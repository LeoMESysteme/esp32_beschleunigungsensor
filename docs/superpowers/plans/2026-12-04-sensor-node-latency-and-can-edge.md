# Sensor node latency and CAN Edge integration plan

**Goal.** Capture a tap, report it promptly on the Raspberry Pi, and store it exactly once at its original measurement time, including when the network drops during the event.

**First milestone.** Decode an existing Stage 3 tap recording through CAN Edge into its test storage. This can start immediately, in parallel with the firmware integration. A live board and Wi-Fi are needed only for later milestones.

**Scope.** The node is the XIAO ESP32S3 with IIS3DWB and ESP-IDF 6.0.2. CAN Edge is the ME-Systeme Raspberry Pi application. Its existing GSV-32 reader accepts measurement type `0xF0`. The ESP uses types `0xE0` through `0xE6`. Preserve the gateway's read-only device policy and the project's USB recording workflow. [Node concept](../../firmware/sensorknoten-konzept.md) · [USB wire format](../../usb-schnittstellen.md) · [Gateway reader at the reviewed revision](https://ds1515.me-systeme.de/m.ziebura/can_edge/src/commit/1f87c2d592d809e6388f858b2a7c472b4cbc387d/src/can_edge/gsv32_reader_worker.py#L508)

## Starting evidence and scheduling

| Evidence on 2026-12-04 | Planning consequence |
| --- | --- |
| Stage 3 reached `main` at `8d00984`. Its tap test produced 10 complete events and 524,000 event samples. The recorded one-hour, 96-million-sample run was Stage 2. | Keep these as separate baselines. Collect the 24-hour quiet result for Stage 3. |
| Four 30-second captures at 5/10 MHz with polling/queued DMA passed the frame verifier. At 5 MHz, capture-task active time fell from 57.4% to 29.5%. At 10 MHz with DMA it was 28.7%. | Use 5 MHz DMA as the comparison setting. Check the owning agent's endurance result before booking the board. |
| At 5 MHz DMA, consecutive FIFO reads were 2.399 ms apart at the median and 4.818 ms at p99. The current fast trigger decides every 100 ms. | Timestamp acquisition, decision and Pi receipt separately. FIFO-read spacing alone cannot establish alarm latency. |
| The Stage 2 worktree splits USB, shell and framing into new modules. The DMA worktree extends Stage 3's older USB files with events and SPI commands. | Inspect both working trees before assigning firmware work. One owner should integrate these overlapping paths. |

**Order.** Start A and B in parallel. C can start offline on the same recordings as B. D integrates A, B and C. E measures the live system after D. F contains experiments whose adoption depends on those results. At each handoff, record the owning repo, revision, fixture or capture, settings and outcome next to the checkbox. Coordinate physical board time with the current DMA run.

## A. Integrate the firmware baseline

- [ ] Inspect `feature/sensor-node-stage2`, `feature/spi-dma` and current `main`. Reconcile the transport split with the Stage 3 event encoder, trigger shell commands and SPI settings. Check the normal entry points in `main/main.cpp`, the data sender, frame builder and shell dispatcher. Preserve USB auto-start/STOP in the laboratory profile.
- [ ] Run `scripts/check.ps1`, the Python suite with `python -m unittest discover -s tests`, and the repository's USB shell check on the combined firmware. Exercise raw and GSVmulti modes, event start/end, event RAW, and SPI status/mode selection. For the recorded tap fixture run `python scripts/capture_xyz.py verify <tap.xyz>`, `python scripts/window_stats.py check <tap.xyz>` and `python scripts/events.py check <tap.xyz> --learn 120` with the original capture settings. Retain the verifier reports.
- [ ] Reuse a completed one-hour 5 MHz DMA result for the matching revision if available. Otherwise schedule the run. Record zero FIFO overruns, SPI/tag errors, CRC failures and missing samples. Verify on the combined build after changes to capture or transport. Run the separate 24-hour quiet test with an armed trigger and record time armed, event count, ring maximum and errors. The quiet-test target is zero events.

## B. First gateway slice from a recording

- [ ] In the CAN Edge repository, create an ESP input beside `src/can_edge/gsv32_reader_worker.py`. Reuse eligible framing/CRC code from `gsv32_protocol.py` and use the ESP verifier as the reference for payloads. Feed the same decoder from a file, USB CDC and later a TCP byte stream. Add fixture cases for split reads, several frames in one read, a bad CRC and a missing spectrum chunk.
- [ ] Decode INFO, STATS, SPECTRUM, EVENT, both RAW streams, STATUS and ERROR. Map per-axis statistics to the existing DAQ units. Assemble each spectrum by axis, period and first bin. Join event start/end to raw ranges. Use the sample rate belonging to each stream: native for stream 0 and resampled 10 kHz for event stream 1. Map window timestamps to the gateway convention of the final sample.
- [ ] Replay the Stage 3 fixture into test storage. Compare stats and spectra with the Python reference. Expect 10 paired events, 524,000 event samples and contiguous indices in the documented event ranges. Feed the file again under the same capture identity and expect the same stored counts. Feed the GSV-32 reader its existing fixtures to confirm compatibility. Then repeat with a short live USB capture on the Pi. [Gateway DAQ example](https://ds1515.me-systeme.de/m.ziebura/can_edge/src/commit/1f87c2d592d809e6388f858b2a7c472b4cbc387d/config.local.yaml.daq_influx.example#L25)

## C. Reduce the alarm delay and bound output backlog

- [ ] In `scripts/events.py` and `tests/test_events.py`, implement a reference for the first peak threshold crossing on the existing filtered 10 kHz stream. Exercise impulses at the first and last samples of a 100 ms chunk, a chunk boundary, quiet noise and repeated crossings. Measure the lead over the current detector on the same tap fixture and compare confirmed event counts on the quiet fixture.
- [ ] In `main/monitor.cpp`, latch axis and crossing sample index immediately. Offer a provisional notification by the end of the current acquisition block. Give it an event identity so later confirmation/end cannot count it twice. Keep the existing baseline, hysteresis and pre/post-trigger ranges. Agree on a versioned notification encoding with the gateway before enabling it by default. Exit when the reference and firmware agree on the crossing index and every confirmed event has one lifecycle.
- [ ] In the integrated data sender, let a pending alert run at the next frame boundary. Alternate spectrum chunks with waiting raw traffic and give event RAW a bounded service interval even during a continuous raw stream. Track the oldest queued sample age and loss counters per stream. Exercise simultaneous alert, spectrum and both raw streams with a deliberately slow consumer. Verify ordering within each stream, bounded alert delay and explicit reporting of any discarded range.

## D. Autonomous acquisition, Wi-Fi and replay

- [ ] Add a field acquisition profile that continues sampling across USB and TCP disconnects. Give the gateway and the optional USB observer independent cursors into buffered output. Keep capture commands and connection-triggered recording available in the existing lab profile. Verify that attaching or unplugging USB during a gateway recording preserves the session and sample indices.
- [ ] Extend INFO with a stable device ID and an acquisition-session ID. Specify version compatibility, sequence rollover, reset and the units of every index and timestamp in `docs/usb-schnittstellen.md`. Use a sample-index/time anchor per stream. Historical event RAW currently carries its packaging time, so derive sample UTC from the anchor and sample index. Deduplicate by device, session and extended sequence before updating live clock estimates. Persist enough gateway state to resume after a gateway restart.
- [ ] Serve the frames over Wi-Fi/TCP on port 5001. Replay an overlap after reconnect while acquisition continues. Size the PSRAM buffer against the enabled profile, replay overlap and catch-up time. At 195 KiB/s the full lab stream alone needs about 5.7 MiB for 30 seconds. Record measured free memory with Wi-Fi active. Define an overflow policy that preserves event metadata and reports missing sample ranges.
- [ ] Disconnect Wi-Fi for 30 seconds with a tap during the outage. Compare Pi output with an uninterrupted reference. Expect one event at its original time, complete pre/post samples in the supported field profile, no duplicate writes and continued capture. Repeat with a Pi restart, a node reboot, and an outage beyond buffer capacity. Expect distinct sessions after reboot and an explicit gap after overflow.

## E. Measure latency and scale on the Pi

- [ ] Capture a common reference impulse, INT1, an ESP decision GPIO and a Pi decoder GPIO on one timebase. Report median, p95, p99 and maximum from impulse to decision and to Pi receipt. Record USB/TCP mode, spectrum interval, sample count, false alarms, ring peak and oldest queued age. Repeat under spectrum traffic and during replay. Agree on the application latency target from this baseline.
- [ ] Fill the 1,440-minute baseline with representative values before a stress run. Arrange for median/MAD recomputation, FFT and active sending to coincide. Measure maximum FIFO service delay and check counters. Compare 32- and 64-sample watermarks at 5 MHz DMA on the same fixture. Adopt 32 only if p99 latency improves with the required data integrity and CPU margin.
- [ ] Replay 1, 5 and 10 independent node identities into the Pi, including simultaneous events and reconnects. Compare the lab profile (~195 KiB/s per node) with a proposed field profile of 1 Hz statistics and band features, one staggered full spectrum per minute, and raw files on events. Measure Pi CPU, spool growth/drain time, database writes and event delivery. At 10 nodes, one XYZ spectrum per second per node yields 61,470 bin values/s. Choose a deployment limit from sustained runs with bounded backlog and complete event recovery.

## F. Extract more diagnostic information from the sensor

- [ ] Count clipped native samples per axis and event. Compare ±2 g, ±4 g and ±8 g on repeatable impulses with the same mounting. Store range, scaling, orientation and calibration with each recording. Select the lowest range that retains the target peaks and document noise at that setting.
- [ ] Prototype a two-second native pre-trigger ring before the resampler (~320 kB for XYZ int16). Capture the same event at native rate and through the existing 10 kHz analysis. Compare useful energy above 4.5 kHz and try envelope analysis on a machine-specific resonance band. Check cache, FIFO and Wi-Fi effects before enabling the ring in the field profile.
- [ ] Validate the absolute rate against a timed data-ready/reference signal. For multi-node timing, inject a common impulse and report relative offset and drift over the intended recording duration. Use the result to decide whether software time mapping meets the application's correlation requirement.

**First deliverable for review.** A verified tap fixture ingested by the gateway, with the expected event count, raw ranges and storage timestamps, plus the integration status of the two active firmware branches. The final field acceptance run adds the 30-second outage, the 24-hour quiet result and the measured alarm-latency distribution.
