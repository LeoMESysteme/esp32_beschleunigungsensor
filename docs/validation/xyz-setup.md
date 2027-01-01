# XYZ setup: baseline and validation

[Project overview](../../README.md) · [Implementation plan](../superpowers/plans/2026-12-16-xyz-setup-und-fehlererkennung.md) · [Event detection](../firmware/ereigniserkennung.md) · [USB interfaces](../usb-schnittstellen.md)

This page records the state before the XYZ setup work starts (step M0 of the plan). Later acceptance runs A1 to A3 are compared with it. **Status 2026-12-16: the USB part is complete.** The [open points](#open-points) do not block the read-only step (F1, T1 over USB).

## Revisions

| Part | Revision | Note |
| --- | --- | --- |
| Firmware repository | `4245b5d` | Start of `feature/xyz-setup`. Firmware sources are identical to `3cb0408` |
| Firmware on the board | `3cb0408` | According to the bench log. The firmware does not report its own revision |
| CAN Edge `main` | `1f87c2d` | Read from the server on 2026-12-16 |
| CAN Edge ESP input | `f2f06ba` | Pull request 3, not merged |
| Stage C reference | `5d3e0c3` | `research/stage-c-prototype` |
| Band energy reference | `984759e` | `research/band-energy-shadow` |

## Bench

| Item | State on 2026-12-16 |
| --- | --- |
| Board | Seeed XIAO ESP32S3, one board. A1 needs a second one |
| Sensor | IIS3DWB on STEVAL-MKI208V1 with STEVAL-MKIGIBV2, `WHO_AM_I` `0x7B`, ±2 g |
| Reads | Timed FIFO reads, SPI 5 MHz with DMA |
| Preset and output | `machine`, `output usb`, `mode monitor` |
| Learning state | Default settings (`learn` 1 h). The learned band was cleared by the bench tests of this day |
| Memory, idle | 166 KB internal heap free, largest block 124 KB, 5,075 KB PSRAM free |
| Error counters | FIFO 0, SPI 0, tag 0, dropped 0 |
| Mounting, supply | Not recorded yet |

## Checks at the start

| Check | Result |
| --- | --- |
| `python -B -m unittest discover -s tests` | 108 tests, 97 passed, 11 skipped because SciPy is not installed |
| `node --test tests/test_xyz_live_events.mjs` | **0 of 12 passed.** Repaired, see below |
| C++ host tests | 3 of 3 passed with `scripts/check_setup.ps1`, added in this step |
| `scripts/check.ps1` (format and firmware build) | Passed. App 929,504 bytes, 70 % of the app slot free |

**Defect found in the baseline.** The 12 browser tests of XYZ Live had failed since `67153cd` (2026-12-14). Neither the pre-push hook nor the CI ran them. Since 2026-12-30 the [pre-push hook](../setup.md#tests-before-every-push) does.

- All 12 stopped at `frameWaiters is not defined`. The page was correct; the test harness did not know a new variable of the port code.
- One test still expected the old rule that a band group needs a statistics window. Since `67153cd` the page publishes every complete group on purpose. The test now checks that rule and that an incomplete group is dropped.

## Reference recordings

The recordings are in [`tests/fixtures/xyz_setup`](../../tests/fixtures/xyz_setup/manifest.json). The manifest lists origin, firmware, settings, SHA-256 and expected values. [`test_xyz_setup_fixtures.py`](../../tests/test_xyz_setup_fixtures.py) checks every file with `capture_xyz.verify` and `events.check`.

| Case | File | Expected |
| --- | --- | --- |
| Monitoring | `monitoring-arms.xyz.gz` | 121 windows, arms in window 31, no event |
| Normal event | `event.xyz.gz` | 181 windows, 1 fast-path event with 46,000 raw samples |
| Learned band | `band-learned.xyz.gz` | 101 windows, 1 event from the window check |
| Full rate | `full-rate.xyz.gz` | 82,944 raw samples, 3 windows and 3 spectra that match the raw samples |
| Interrupted recording | `interrupted.xyz.gz` | Recorder killed: rejected because the final STATUS is missing, 8 complete band groups |
| Next capture, same boot | `after-interruption.xyz.gz` | 13 windows, indices start at 0, armed from window 0, learned count continues at 110 |
| Rhythm mode without impacts | `rhythm-no-impacts.xyz.gz` | 13 windows, rhythm flag set, no event |
| Restart with a stored band | `band-restored.xyz.gz` | 91 windows, armed from window 0, 2 fast-path events |
| Impact rhythm | [`impact_rhythm_test.cpp`](../../tests/impact_rhythm_test.cpp) | Synthetic impacts, 8 cases |

The original of `event.xyz.gz` is described in the bench log as run 4 of 2026-12-11. The large originals stay local, including a 60 s full-rate recording of 2026-12-16 whose 60 windows and 60 spectra match the raw samples.

- After the killed recorder the node returned to `idle` by itself, and all error counters stayed at 0.
- The bench was not undisturbed on 2026-12-16. Seven events occurred in the captures, and in the 60 s recording the sensor was moved. These captures show the data path, not the false alarm rate.

## Research references

The reference calculations for the later detectors are part of this branch, so their tests need no research branch:

| Later step | Files | Source | Tests |
| --- | --- | --- | --- |
| D2, slow changes | [`stage_c.py`](../../scripts/research/stage_c.py), [report](../research/stage-c-prototype.md) | `5d3e0c3`, unchanged | 15 passed |
| D3, frequency bands | [`band_energy.py`](../../scripts/research/band_energy.py), [report](../research/band-energy-shadow.md) | `984759e`, unchanged | 12 passed |

Both tests generate their input themselves. The measured results in the reports use local recordings.

## F1: read-only device state

**Status 2026-12-16: passed with a simulated node and on the board (firmware `6383c15`).**

| Check | Result |
| --- | --- |
| `setup_service_test.cpp` | Passed. Two devices and firmware versions, a build with fewer settings, an unknown, a missing and a failed sensor |
| Shell and JSON agree | Passed. Every value of the JSON reply appears in the text, in the same order |
| Reading changes nothing | Passed. No request, including the refused ones, called a function that starts a capture, changes a setting or writes flash |
| `test_xyz_setup_contract.py` | 9 tests passed |
| Firmware build and format | Passed |

On the board, with the sensor at rest:

| Check | Result |
| --- | --- |
| 300 requests while idle, with 30 learned windows | `read` and the learning state stayed the same. No write, no restart, no capture |
| 252 requests during a 30 s full-rate recording | Recording complete: 805,760 samples, 30 windows and 30 spectra, all error and loss counters 0, ring peak 17 of 128 blocks |
| Range changed to 8 g and back | Reported as pending and unsaved at once, saved within 5 s with one write per change |
| 10 s in the monitoring profile | Profile reported, spectrum interval `suspended` and not pending |
| Request for another `deviceId`, `apply` | `wrongDevice`, `notSupported` |
| Memory, idle | Internal heap unchanged (166 KB free, largest block 124 KB), PSRAM 13 KB less (5,062 KB free) |

Not checked on the board: a missing or unknown sensor, and a trigger in `status`, because no event occurred.

## T1 and P1: setup page over USB, read-only

**Status 2026-12-16: passed with a simulated port, in a browser and with the page code on the board. A person has connected the board in the browser on the same day. Which browser it was is not recorded.**

| Check | Result |
| --- | --- |
| [`test_xyz_setup_transport.mjs`](../../tests/test_xyz_setup_transport.mjs) | 16 passed. USB and the simulator give the same replies. Split data, late and damaged replies, old firmware, busy port, pulled cable |
| [`test_xyz_setup.mjs`](../../tests/test_xyz_setup.mjs) | 16 passed. The page sends only `describe`, `read` and `status` |
| [`test_build_xyz_setup.py`](../../tests/test_build_xyz_setup.py) | 4 passed. A missing marker stops the build |
| Page in a Chromium browser with a simulated port | Wrong port, cancelled choice, connection, lost cable, three simulated nodes, widths 1440, 820 and 480 px |

On the board (firmware `6383c15`), with the page code running in Node.js on the real ports:

| Check | Result |
| --- | --- |
| Greeting of the shell after opening, 20 times | 55 to 74 ms |
| Data port chosen by mistake | Closed after 242 ms without a received byte. The node starts a recording after 350 ms |
| 126 requests | Settings, learning, events, errors and losses unchanged, no capture started |

The browser opens a port through its own list, which a test cannot operate. Its delay is therefore not measured.

The page was redesigned afterwards (`22759d1`). The table above describes the first version. The new page also plans changes, asks the node with `validate` and gives out shell commands.

| Check of the redesigned page, 2026-12-16 | Result |
| --- | --- |
| Node.js tests of setup page, transport and live view | 54 passed |
| `build_xyz_setup.py --check` and its tests | Passed |
| Page in a browser with a simulated node and a simulated port | Passed, reported by the author of the redesign |
| 20 shell commands pasted at once on the board (`0203e07`), 5 times each with CR, LF and CRLF | All answered in order, no character lost. The commands repeated the current values, so nothing changed |

## F2: one check for every change

**Status 2026-12-16: passed with a simulated node and on the board (firmware `0203e07`).**

| Check | Result |
| --- | --- |
| `setup_validation_test.cpp` | Passed. The lowest and highest valid and the first invalid value of all 14 numeric settings give the same result by shell command, in a complete profile and, for the three it knows, by data port line |
| One invalid value in a valid package | Settings, learned band, preset name and write counter unchanged |
| Built-in presets | All 4 valid |
| Damaged saved settings | Only the invalid values fall back to their defaults, also without a sensor |
| `validate` repeated 100 times | Same reply, `read` unchanged, no write |
| Faults planted in the rules | 4 of 4 noticed: a wrong limit, an ignored refusal, accepted infinity, GSVmulti over TCP |
| `test_xyz_setup_contract.py` | 11 tests passed, 24 examples |
| Firmware build and format | Passed |

On the board, with the sensor at rest:

| Check | Result |
| --- | --- |
| 14 invalid shell commands, each also as `validate` | Same error name both times. Settings unchanged, no write |
| `nan` and `inf` | `outOfRange` |
| 50 times `validate` with a preset | Same reply, no write, no capture |
| `spi poll` during a capture | `busy`, by shell and by `validate` |
| Data port: 5 invalid lines | ERROR frame with the error name and the setting, nothing changed |
| Data port: `LEARN 7200`, `HORIZON 7200`, `MODE FIXED`, `K 4` | Set, and the three checked values were active within the next windows |
| Error and loss counters after that capture | All 0 |
| Preset `rail-bogie` plus four own values, then a restart | All settings loaded as saved |
| Memory, idle | 189 KB internal heap free, largest block 144 KB, PSRAM 5,058 KB free |

Not checked on the board: a missing sensor and damaged saved settings. Afterwards the starting settings were restored.

**Defect found and repaired.** The data port kept only 8 characters of a line and ignored longer ones without a message. `LEARN 600`, `MODE FIXED` and every `HORIZON` therefore never had an effect, only `RESET` and short `K` values did.

Two rules are stricter than before:

- Whole seconds must be whole. `trigger pre 2.5` was cut to 2 and is refused now.
- `range`, `spi` and `preset` are refused without a working sensor, as `describe` reports it. Trigger settings still work.

## F3, part 1: atomic storage of the settings

**Status 2026-12-18: passed offline with a simulated NVS and on the board (firmware `9378a7c`).** `apply` followed in [part 2](#f3-part-2-apply-and-activation).

| Check | Result |
| --- | --- |
| `setup_transaction_test.cpp`, restart after every step | Passed. Each of the 4 storage steps of a save (write slot, read back, write selection, read back) cut before, after and during the write, from 3 start states (nothing saved, slot a active, slot b active), and a second cut save after the restart: always the complete old or new record, and the next save works. 36 cases |
| Full flash, unclear write results | Passed. A full flash, a write that stored the value but reported an error, a damaged value with an error and a damaged value reported as success at each step: the result of the save says exactly what a restart finds, and the store in RAM agrees with the flash |
| Damaged and newer records | Every single damaged byte of the selected slot and of the selection record is noticed; the other complete slot is used. Two damaged slots or a newer layout are reported, saving is blocked and nothing is overwritten |
| Migration | `node/settings` formats 1 (output USB) and 2 are copied once as revision 1 with all values; the next boot writes nothing and leaves `node/settings` unchanged. A cut at any step of the migration leads to the same values at the next boot. Unreadable old records are reported and not migrated |
| Saved band | Restored only with the same range, learning time, mode, horizon and quantile; other settings do not block it. Damaged or non-finite bands are refused |
| `setup_validation_test.cpp`, revisions | Before the restore every change is `busy` and nothing is written. Each change that alters a value is one revision and one save request, by shell, data port, package, preset and `mode`/`output`. The same values again, a refused package and a busy data stream are none. A value refused at boot makes the corrected values the next revision |
| `setup_service_test.cpp` | `read` reports `configRev`, `activeRev` and the new `stored` members; `validate` reports `configRev` |
| Faults planted | 5 of 5 noticed: no read-back of the slot, no new read after a failed selection write, the selection written before the slot, a revision for equal values, format 1 read as TCP |
| `test_xyz_setup_contract.py` | 11 tests passed, 24 examples. The examples changed only by `settingsFormat` 3, `configRev` numbers and the new `stored` members |
| Python, node and firmware checks | `unittest discover` 155 tests (11 skipped), `node --test` 54, firmware build and format passed |

On the board (firmware `9378a7c`, first started on the saved settings of `0203e07`), with the sensor at rest. The numbers refer to the board checks in the [plan](../superpowers/plans/2026-12-16-xyz-setup-und-fehlererkennung.md#f3--profile-atomar-speichern-und-wirkung-nachweisen):

| Check | Result | Numbers |
| --- | --- | --- |
| 1. First boot after `0203e07`, then a restart | Passed | `boot` `migrated`, `configRev` 1, `savedRev` 1, `writes` 1, `problem` null, all 21 values as under `0203e07`. Next boot `slots`, `writes` 0 |
| 2. Back to `0203e07` and forward again | Passed | `0203e07` starts with the same values, `9378a7c` then boots from `slots` with the same values. A change made under `0203e07` in between was lost without a message; part 2 reports it as `legacyChanged` |
| 3. One change by shell (`trigger k 4`), data port (`K 4`) and preset | Passed | `configRev` and `writes` +1 each, the same change again +0. Shell `ok` after 50–53 ms, with `savedRev` = `configRev` at once |
| 4. `mode raw`, `mode monitor`, `output usb` | Passed | +1 per mode change, repetitions +0. `output usb` while on USB +0; a switch to TCP was not checked |
| 5. 10 changes during 60 s at full rate | Passed | `configRev` 9 → 18 (9 real changes), all active at 29 s. `verify`: 1,609,536 samples, 60.13 s, FIFO/SPI/tag/dropped 0, ring peak 16 of 128 |
| 6. Restart 0–200 ms after a change, 8 rounds | Passed with a limit | Always the complete new state, `boot` `slots`, `problem` null, `configRev` = `savedRev`. See below |
| 7. Requests in the first 1–2 s after boot | Not observable | See below |
| 8. Band and range | Passed | Band learned at ±2 g and saved (`bandWrites` 1). `range 4` and a restart: `bandProblem` `otherRange`, band not used. Range change while learning: `rangeChanged`, band not saved |
| 9. `store` | Passed | Revision, saved state and writes match `setup read`. NVS entries 127 → 137 (migration) → 143 of 2016 |

Not reachable on the board:

- **An abort in the middle of an NVS write.** `download` restarts the node 300 ms after the command, and a save takes about 50 ms. Only the host test covers a cut write. A power cut during a series of changes was not part of the run.
- **The boot gate `busy … restoring`.** The first shell reply came at 0.52 s of uptime, when the restore had already finished: no `busy`, `ok` at once. The data port opened at 0.73 s started its capture after the usual 350 ms.
- `store forget` was not run, so that the saved settings stayed in place.

The memory is in the [table of part 2](#memory-on-the-board). No crash and no unexpected restart in about 20 boots.

## F3, part 2: apply and activation

**Status 2026-12-18: passed offline and on the board (firmware `412aa2e`).** [`apply`](../xyz-setup-protocol.md#apply), the activation of a whole candidate, `problems`, `presets.*.values`, `read.activation` and the [machine mode](../xyz-setup-protocol.md#long-requests-in-a-frame).

| Check | Result |
| --- | --- |
| `setup_apply_test.cpp`, real service, slots and boot code on a simulated flash | Passed. 200 rounds of two applies on the same `baseRev` in two threads: exactly one `ok`, the other `staleRevision`, one revision saved. 50 rounds of the same request twice at once: the same reply. A lost reply: five repetitions and one with other spacing and number forms give the identical reply, no write. Saved, restarted, repeated: the same `configRev`, no write; other content under that ID `requestIdReused`. Another node, missing or malformed `baseRev`, refused packages: no revision, no write, no change of a value, and the ID is not remembered. A failed save: `notSaved` with `configRev` and reason; after a restart the old revision |
| `setup_service_test.cpp` | All examples, every problem of a refusal listed, preset values, largest replies. A change during a capture: nothing is active before the boundary, the window settings follow at the window end, a range holds every value back until the capture start, then all of it is active at once |
| `setup_validation_test.cpp` | A shell change during a capture is staged as a whole, the window end does not take a range, the capture start takes all of it |
| `machine_frame_test.cpp` | Headers and non-headers, a complete frame, a wrong checksum, Ctrl-C, a timeout, a frame longer than the buffer consumes all its bytes |
| Reply sizes | Largest `describe` 5724 bytes of 8192 (5720 as text). The test requires 1024 bytes of headroom |
| Changes of older firmware, `setup_transaction_test.cpp` | Passed. The migration records a CRC-32 mark of `node/settings`. A record changed later by older firmware is reported at every boot (`legacyChanged`), not taken over and nothing is written, until a saved change marks it anew. Slots without a mark (firmware before it) and a damaged mark compare the values instead. A power cut between the migrated slots and the mark reports nothing. 3 of 3 planted faults noticed: no mark comparison, no value comparison, no mark at the migration |
| Stack | `-fstack-usage` of the firmware build: deepest new frames `setup::check` 304 B, `setup::apply` 208 B, `Service::apply` 176 B; the apply path from the shell task stays below 2 KB of its 4096. The capture task adds `start_capture` and `activate_stage` (144 B). Frame buffer 2 KB and the problem list in PSRAM |
| Faults planted | 7 of 7 noticed: no `baseRev` check, `baseRev` checked before the repetition, no staging during a capture, a range taken at the window end, the frame checksum ignored, the request ID not written to flash, only the first problem listed |
| `test_xyz_setup_contract.py` | 14 tests passed, 34 examples. The examples changed by `operations.apply`, `presets.*.values`, `read.activation`, `problems` in refusals and the new `apply` examples; `not-supported` now uses `preview.start` |
| Python, node and firmware checks | `unittest discover` 171 tests (11 skipped), `node --test` 54, firmware build and format passed |

On the board (firmware `412aa2e`, standard build, started on the slots of `9378a7c`), all 9 checks of the plan passed. The first boot found `boot` `slots`, `configRev` 32, `writes` 0, `legacyChanged` `false` and all 21 values unchanged.

| Check | Result | Numbers |
| --- | --- | --- |
| 1. `setup describe` | Passed | `operations.apply` `true`, all 4 presets with 16 `values`. Replies: `describe` 5,609 B (largest), `read` 2,077 B, `status` 597 B, `validate` with 6 problems 931 B, `apply` with 5 problems 739 B, limit 8,192 B |
| 2. `apply` `{"monitor.k":4}` | Passed | `configRev` 32 → 33, `writes` 0 → 1, effect `nextWindow`. The same line again: byte-identical reply, no write. Same `requestId` with k 5: `requestIdReused`. New `requestId` with `baseRev` 32: `staleRevision` |
| 3. Refusals | Passed | Other `deviceId` `wrongDevice`, no `baseRev` `badRequest`, one bad value among valid ones `outOfRange` naming only that setting, 5 bad of 7 changes all 5 in `problems`, unknown preset `notAllowed`. `configRev`, `writes` and values unchanged each time |
| 4. Restart right after the `apply` reply, 3 rounds | Passed | `download` 0 ms after the reply. After the restart the new `configRev` (34, 35, 36) is saved, `boot` `slots`. The same request again: `ok`, the same `configRev`, effect `null`, no write |
| 5. `apply` during 60 s at full rate | Passed | `monitor.k` alone: `waiting` `nextWindow`, active after 0.86 s (`activeRev` = `configRev`). `range_g` 8 with k 5: `waiting` `nextCapture` until the end, ±2 g and k 4 stay active. `verify`: 1,608,256 samples, 60.09 s, ring peak 18 of 128, FIFO/SPI/tag/dropped 0. Next capture: INFO ±8 g, k 5 active, `verify` passed |
| 6. Machine frames (`zlib.crc32`) | Passed | `apply-profile` from the contract examples (555 B): `ok`, +1 write; the same frame again: the same reply, no write. Wrong checksum `badChecksum`, half sent `incomplete` after 1.25 s, Ctrl-C `incomplete` after 0.27 s, 3000 B of `status\r` `tooLong` with no `status` run and one prompt. Echo, backspace and Ctrl-U unchanged after each case |
| 7. Line length | Passed | 224 characters run, 225 and 307 give `error command too long`. `setup frame 10` without a checksum is an ordinary command |
| 8. `legacyChanged` | Passed | `0203e07`, `trigger k 4`, back to `412aa2e`: k 3 from the slots, `legacyChanged` `true` and the hint in `store`, still `true` after a restart with `writes` 0. A saved change: `false`, also after a restart |
| 9. Shell, data port, pasting | Passed | Shell setters and data port `K`, `LEARN`, `MODE` +1 revision and +1 write each, repetitions and refused values +0, `K 99` gives an ERROR frame with `outOfRange monitor.k`. 19 pasted commands with CR, LF and CRLF, 5 times each: all answered, nothing changed |

**Behaviour to know.** When values change while no capture runs, `read` shows `activeRev` `null` and the last used values as `active` until the next capture, for example range 8 and k 5 after check 5 while 2 and 3 were set. The values are already handed over; `active` reports the state of the last capture or window. This matches the protocol text, but a program must not read it as a failed activation.

As in part 1, an abort in the middle of an NVS write is not reachable on the board, because `download` restarts 300 ms after the command. No crash and no unexpected restart in about 12 boots.

### Memory on the board

Shell `status`, compared with F2:

| State | Internal free | Largest block | PSRAM free |
| --- | --- | --- | --- |
| F2, `0203e07`, idle | 189 KB | 144 KB | 5,058 KB |
| `9378a7c`, idle | 190 KB | 144 KB | 5,057 KB |
| `9378a7c`, during a capture | 163 KB | 124 KB | 5,057 KB |
| `412aa2e`, idle | 190 KB | 144 KB | 5,053 KB |
| `412aa2e`, during a full-rate capture | 163 KB | 124 KB | 5,053 KB |

The internal heap is unchanged. Part 2 takes 4 KB of PSRAM, among them the 2 KB frame buffer. The stack reserve was not measured on the board, because the firmware has no command for it.

## F4: preview and autonomous capture

**Status 2026-12-18: D2 and D3 passed the board re-check on `708fb1b`** ([results](#f4-board-re-check-of-708fb1b)). [`preview.start` and `preview.stop`](../xyz-setup-protocol.md#previewstart-and-previewstop), capture owner and epoch, the [stream start frame](../usb-schnittstellen.md#stream-start), shell `acquisition start|stop` and the request queue of the data task.

| Check | Result |
| --- | --- |
| `preview_session_test.cpp`, the real `acquisition::Arbiter` in a simulated node that steps in 100 ms | 19 tests passed. Classic program: the first connection starts its capture after 350 ms, closing ends it, a reconnection begins with a new capture and epoch, STOP is not followed by a second automatic start. Without a preview no frame reaches the setup client. Preview from idle: start, repeated start (same reply), a second client `busy`, a foreign stop `notOwner`, the owner's stop and a closed port end the preview and its own capture, an unused reservation expires after 10 s, 5 s without progress end it and count a stall. During the autonomous detection: a preview and a classic program join; stopping or losing them leaves sample count, learned state and open event of the capture as they were and keeps the epoch; an incompatible profile is `busy` with `next` `preview.start` and the running profile; stopping the detection hands the capture to a joined preview. Queue: bounded at its size, answers by ticket, 6 threads × 300 requests never get another caller's reply |
| `stream_start_test.cpp` | The stream start is a non-final STATUS with a 48-byte body, every offset as documented, valid CRC |
| `test_capture_xyz.py`, `test_xyz_live_events.mjs` | A monitoring stream with a stream start after INFO verifies in `capture_xyz.py` with the same samples and windows, and the live view keeps streaming without a gap or report |
| `setup_service_test.cpp` | New examples `preview-start`, `preview-start-shared`, `preview-busy`, `preview-unavailable`, `preview-stop`, `preview-stop-not-owner`; `not-supported` is gone because this firmware supports every operation. Missing `previewId` and an unknown profile are `badRequest`; GSVmulti and TCP output give `unavailable` with `gsvmulti` and `tcpOutput`. No preview request changes a setting |
| `test_xyz_setup_contract.py` | 15 tests passed, 38 examples. Refused preview requests name `owner` and `next` or `reason`, `profile` only with `next` `preview.start`; `status` has `acquisition.owner`, `acquisition.epoch`, `losses.preview` and `losses.previewStalls` |
| Faults planted | 8 of 8 noticed: no ID check in `preview.stop`, a closed port stopping a joined capture, a join increasing the epoch, the autonomous detection taking over a full-rate capture, a stall counted without waiting output (arbiter); `capture` always `own`, a wrong epoch offset in the stream start, no `previewId` check (service and frame) |
| Stack | `-fstack-usage` of the firmware build: data task `next_frame` 672 B, `run` and `carry_out` 288 B each, `stream_start` 256 B. A preview request from the shell task goes through `Service::preview` 80 B and `data_stream::preview` 128 B, below 2 KB of its 4096 together with `collect` (848 B) |
| Python, node and firmware checks | `unittest discover` 186 tests (none skipped in this environment), `node --test` 55, 13 host tests, firmware build and format passed, page and tour up to date |

Classic byte streams were not compared on the host: `data_stream.cpp` needs FreeRTOS, the timer and the ports. A classic program on a free capture runs the same frame order and sends no new frame; the board checks below compare its recordings with the earlier ones. Since the fixes below, `raw_stream_test.cpp` runs the real stream code on the host.

### F4 board check of `00e62e7`

Standard build, flashed over the ROM port, NVS neither read nor erased. Passed: USB full rate 60 s (1,608,384 samples, ring peak 18 of 128, all counters 0, as with F3), USB monitoring 60 s, STOP and START on one connection (own final STATUS each, epoch 3 → 4), a new connection (start after 350 ms, epoch 5), TCP monitoring with `verify --tcp`, the frame parser of the live view on all recordings, `acquisition start` with learning and a preview that joined it (stream start owner 2, joined 1, next window = first STATS index, an event with 138 event raw frames and no sequence gap), closing the port or `preview.stop` with the capture running on (also with an open event), `busy`, `notOwner` and a profile wish during the autonomous capture, a stalled preview port (ended after 4–6 s, `previewStalls` 1, the capture went on), `acquisition stop` handing the capture to a joined preview or program, and the paste and apply regressions of F2 and F3. No losses, no restart. The status reply grew from 597 B to 953 B.

| Defect | What the board showed | Fix |
| --- | --- | --- |
| D1 | `capture_xyz.py record … --profile monitoring` during `acquisition start` got, after its STOP, a final STATUS with first block time 0 and FIFO wake-ups 0. `record` and `verify` stopped with "No FIFO reads" | The final STATUS of a joined program carries the totals of the capture since its start, from one snapshot ([frame format](../usb-schnittstellen.md#stream-start)). `verify` checks the rate over the whole capture, reports `joined`, `acquired_before_samples`, `events_open_at_join`, and accepts the end of an event that began before the join |
| D2 | A preview sent INFO and its start at once on DTR. pyserial on Windows raises DTR before it empties its receive buffer: INFO was missing in 3 of 4 starts, twice the start frame too. With DTR after opening: 3 of 3 complete | A preview begins only after the claim line, which the client writes after it opened the port. `696fcfb` also held the first frame until 350 ms after the port opened; that hold caused D3 and was removed |

The board also showed 65 KB less free PSRAM than F3 (4,988 against 5,053 KB), see [PSRAM](#psram-after-f4).

### F4 fixes after the board check

**Status 2026-12-18: passed offline, not yet on the board.**

| Check | Result |
| --- | --- |
| `raw_stream_test.cpp`, the real `RawStream` and `Arbiter` with a simulated capture, processing, monitor and port, stepped in 1 ms | 13 tests passed (after the D3 fix below). Classic session: nothing for 350 ms, then INFO and STATS from index 0 without a stream start, numbered frames, every band header after its STATS and followed by nine channels; STOP ends with the final STATUS and the release; no second automatic start. Closing the port stops and releases the own capture. The release waits for the final STATUS of a port that stopped reading. A refused setting gives its ERROR frame and the session goes on. An unavailable sensor gives one ERROR, also after a refused `START`, `FULL` or `MONITOR` (review nit a). A joined program gets INFO, the stream start (owner, joined, boot, epoch, next window = first STATS index) and after STOP a final STATUS whose sample count, first and last block time and wake-ups are those of the capture (D1); the capture runs on. A claimed preview: nothing for 300 ms on the open port without a claim (D2), then capture and INFO start on the claim, the port takes no STOP. Another program during a reservation is a classic program, a wrong token and the right token during its session are ignored. A preview of the autonomous capture sends INFO within 1 ms of its claim and leaves the capture running when the port closes. A full-rate preview from idle (D3): INFO before the first block, no block dropped, every RAW frame in order from index 0. A preview that cannot start sends one ERROR |
| `preview_session_test.cpp` | 24 tests passed: the 19 before, with the claim, and the claim itself: a connection without the token stays classic and the reservation still expires, an old token claims nothing, a claim waits for a capture that still stops and then starts the preview, a claim takes neither a joined classic session nor a capture in another profile. A GSVmulti capture has the owner `gsvmulti` and its own epoch; nothing joins or takes it (review nit c) |
| `setup_service_test.cpp` | The `preview.start` reply has `preview.token` (8 hex digits), the same on a repeated request; `status` shows the preview without it. A full request queue gives `busy` with `owner` null and `reason` `queueFull` (review nit d) |
| Fixtures | `-UpdateFixtures` changed two replies: `preview-start` and `preview-start-shared` gained `"token":"5f3e9a01"`, the fixed token of the simulated node. The contract test checks the 8 hex digits and that `status` never shows a token |
| `test_capture_xyz.py` | 45 tests: a joined recording with the totals verifies, with the end of an event that began before the join; without wake-ups it still fails with "No FIFO reads"; only a joined stream may begin with an event end |
| Faults planted | 9 of 9 noticed: release before the final STATUS, joined flag 0 in the stream start, no first block time in the joined final STATUS (before the fix), automatic start after a refused START (before the fix), no epoch for GSVmulti, no `reason` for a full queue (before the fix), no settle delay for a preview, no token check, a claim accepted during a joined classic session |
| Stack | `-fstack-usage` of the firmware build: data task `next_frame` 704 B, `open` 288 B, `stream_start` 272 B, `run` 192 B, `claim` 80 B. The deepest chain of the stream code adds up to about 1.3 KB of 4096, plus library calls such as `snprintf` as before F4; the token is formatted in `run` |
| Python, node and firmware checks | `unittest discover` 188 tests, `node --test` 55, 14 host tests, firmware build and format passed, page and tour up to date |

How the review points were settled:

- **Claim.** `preview.start` only reserves and returns a token from `esp_random()`. The connection that sends `PREVIEW <token>` becomes the preview; every other connection is classic, so a recorder that opens the port by chance keeps its profile and its STOP. The token is not secret from someone who reads the shell; it is not derived from the device ID.
- **a.** A refused `START`, `FULL` or `MONITOR` counts as the start of the connection again, as before F4: one ERROR.
- **b.** `preview.start` no longer starts anything, so it cannot answer ok for a failed start; it still checks the result of what it carries out. A failed start on the claim sends an ERROR frame on the data port and ends the preview.
- **c.** `stream on` of GSVmulti counts in the epoch and shows as owner `gsvmulti`. Nothing can join it: the mode refuses previews and the autonomous detection.
- **d.** The shell answers a full request queue with `busy too many requests, try again`.

Not tested on the host: `data_stream.cpp` itself (request queue in the task, `apply_command`, the GSVmulti epoch bookkeeping in `run`, the token from `esp_random()`), `gsvmulti_stream.cpp`, the shell text of `acquisition`, the TCP port, the capture task filling the new snapshot fields, and the real pyserial timing of D2.

### F4 board check of `696fcfb`

Standard build. D1 (record and verify of a joined program, also with an open event), D2 (5 of 5 plain `serial.Serial` starts with INFO and stream start, during the autonomous capture and from idle), a recorder during a reservation, wrong, old and expired tokens, GSVmulti, memory, full rate and monitoring 60 s, the paste and apply regressions: passed, all counters 0.

| Defect | What the board showed | Fix |
| --- | --- | --- |
| D3 | `preview.start` with `profile` `full` from idle, then `PREVIEW <token>` at once: INFO, stream start and exactly 128 RAW frames, then a final STATUS with 8,192 samples, `dropped` 1, ring peak 128; `losses.blocks` 1, the preview ended. 3 of 3 times. The capture started on the claim, but the D2 hold kept the first frame until 350 ms after the port opened, and the ring of 128 blocks lasts about 0.31 s at 26.7 kHz. Monitoring previews and classic recordings were not affected | The preview sends from its claim on. The claim line is written after the client opened the port, so pyserial has emptied its receive buffer already; nothing is sent on DTR alone, so D2 stays fixed. Host test `a_full_preview_from_idle_loses_no_block` failed before the fix (INFO after the first block; without that check, a dropped block) and passes after it. Board re-check pending |

### F4 board re-check of `708fb1b`

Standard ESP-IDF 6.0.2 build, flashed on ROM COM13 with watchdog reset. USB data on COM14, shell on COM15, Windows and pyserial. The flash write left NVS intact.

| Check | Result | Ring peak (of 128) |
| --- | --- | --- |
| D2, monitoring previews from idle | 5 of 5 starts with complete INFO and stream start. Each ran for about 2.4 s and ended on `preview.stop` | 0 |
| D3, full-rate previews from idle | 3 of 3 starts with complete INFO and stream start. 2,057, 2,081 and 2,080 consecutive RAW frames from sample 0, with a final STATUS on explicit stop | 12 / 15 / 15 |
| Classic USB full rate | `record` and `verify` passed, 60.09 s, 1,608,000 native samples | 17 |
| Classic USB monitoring | `record` and `verify` passed, 61.11 s, 1,635,264 native samples and 61 windows | 0 |
| TCP monitoring | `record` and `verify --tcp` passed, 60.79 s and 62 windows. Counters read over the shell | 0 |
| Autonomous capture with joined USB preview | `acquisition start`, complete INFO and stream start with autonomous owner and joined flag, 38 windows, one complete event from a light tap with 49,984 event samples. The capture kept its owner and epoch after the preview stopped | 0 |

FIFO overruns, SPI and tag errors, dropped blocks, lost windows, lost event frames, preview losses and preview stalls were 0. Shell samples showed 162–186 KB free internal heap (largest block 120–144 KB) and 4,988 KB free PSRAM. The original acquisition mode and learning time were restored. The TCP check used a connected Wi-Fi network. Testing an event during an interrupted Wi-Fi link remains open.

### Saved autonomous start

The host tests exercise a format 3 slot, the transition to format 4, both layouts present, fallback after corruption of the selected slot, and blocked saves when both slots are corrupt. Setup validation rejects non-boolean values. Saving the preference during a capture takes effect in `read` immediately. The boot logic waits for restore, starts at most once in monitoring, and respects an explicit stop. After the board check, a review found that a sensor still initialising at the boot decision cost the whole boot its start without a message. An enabled start now waits for such a sensor, and UART0 logs a skipped or failed start. `tests/preview_session_test.cpp` covers the wait. On the board (firmware of `f314e02`, built from the working tree as `ea6c79f-dirty`, settings format 4), a normal boot with autostart off stayed idle at epoch 0. `acquisition autostart on` (revision 119) and a restart started monitoring on its own: owner `autonomous`, epoch 1, learning. `acquisition autostart off` (revision 120) kept the running capture, and the next restart left the node idle at epoch 0. FIFO, SPI, tag and block losses were 0, with 189 KB free internal heap and 4,988 KB PSRAM. The node was restarted with `download` and an esptool watchdog reset. The wait for an initialising sensor did not occur on the board, because `app_main` waits for the sensor before the restore. The UART0 log line was not read (no UART adapter connected). The board was left idle with autostart off and a learning time of 3,600 s.

On the board, the first build with settings format 4 read the existing format 3 revision 112 with autostart off and no writes. The shell switched it on and revision 113 started a monitoring capture on reboot (autonomous owner, epoch 1). Setup `apply` switched it off while monitoring continued. Reboot with revision 114 left the node idle at epoch 0. During learning at revision 116, unplugging and reconnecting USB changed the boot ID. The same saved revision started monitoring at epoch 1 and learned new windows. There were no FIFO, SPI, tag or loss errors. The test restored the original 3,600 s learning time and left the board idle with autostart off.

### PSRAM after F4

F4 allocates no PSRAM at run time and only 72 B of static PSRAM (`.ext_ram.bss`, the larger setup service). The 64 KB come from code: the firmware runs code and read-only data from PSRAM (`CONFIG_SPIRAM_XIP_FROM_PSRAM`), copied in 64 KB MMU pages at boot. `.flash.text` grew from 713,316 B (`412aa2e`) to 722,152 B (`00e62e7`) and 722,792 B now, past the boundary at 720,864 B, so instructions take 12 pages instead of 11. Read-only data stays at three pages. Getting back would need 1.9 KB less code than now; the code is needed, so nothing was removed. The next page boundary is about 62 KB away.

## P1: claimed preview on the setup page

The USB adapter takes the token from `preview.start`, writes the claim after opening the data port and consumes the binary stream with the parser shared with XYZ Live. Node tests cover the order of selection, reservation, opening and claim, cancellation of an invalid token, stopping with the reservation ID, the simulated stream and rejection of frames from another boot.

The setup page's JavaScript adapter and decoder were run against the physical board on COM15 and COM14 through a Windows serial test bridge. Monitoring confirmed epoch 1 and decoded three statistics windows. Full rate confirmed epoch 2, decoded three windows and received 86,528 native samples. Both sessions reached firmware state `streaming` and returned to idle after stop. INFO and stream start matched the shell identity. There were no CRC or sequence gaps, capture errors or preview losses. Browser-side Web Serial port selection is a separate manual check.

### Pages against the real board

**Status 2026-12-26: passed** with firmware `20e3dfe`, without a person. [`scripts/serial_bridge.py`](../../scripts/serial_bridge.py) serves the pages on `127.0.0.1` and replaces only `navigator.serial` by the two COM ports, so the whole page runs in a browser (Chromium) against the node. **Not covered:** the port chooser and the Web Serial of the browser, and everything that needs a knock or a pulled cable.

| Check | Result |
| --- | --- |
| XYZ Live, monitoring | Learned 30 s and armed. Every window had a complete band group. 360 band values of five windows equal the reply of `baseline` on the shell to its last digit |
| XYZ Live, profile switch | Monitoring to full rate and back, each confirmed by the new INFO frame and without a CRC error or gap |
| XYZ Live, events | With `k` 0.5 and floors 0 the restless Z axis gave events at full rate. One ran to the maximum length and delivered 300,000 raw samples (30 s), with 42 band groups, 42 spectra and no gap in 42 s |
| XYZ Live, wrong port | Shell port as data port and the other way round: named in the page, and a new session starts afterwards |
| XYZ Live, shell panel | Connected beside the stream. It passed over `Version`, `Rule B` and problems of the flash store without a word. Now shown, together with the FIFO level |
| XYZ Live, start | 26 direct starts with `MONITOR` 300 to 400 ms after the port opened, around the automatic start of the node: every one delivered windows and no early end (firmware `9b9faf3`) |
| Setup page, connecting | Cancelled chooser, data port instead of the shell port, then the right port: no capture started |
| Setup page, preview | Monitoring and full rate start in 0.2 s and stop again, `status` shows an idle node. With `acquisition start` the monitoring preview joins (`Shared capture`, same epoch) and leaves the capture running |
| Setup page, refused preview | Full rate during an autonomous capture gave only "Preview refused: busy." It now names the running profile and what to choose |
| Setup page, lost connection | The bridge stopped while the page was connected: "The USB connection was lost" |

In the first runs the preview counted gaps. The node had lost nothing: Windows keeps 16 KB for the port, 80 ms at full rate, and the bridge did not read while the page was busy. It now reads all the time, and a page that stood still for 3 s lost nothing. A browser has to do the same; both pages ask Web Serial for a larger buffer (64 KB and 1 MB). Whether that suffices with a page that stands still is not tested.

```powershell
.venv\Scripts\python scripts\serial_bridge.py --data COM14 --shell COM15
```

Open the printed address, enter for example `__bridge.choose("shell", "data")` in the console of the browser and use the page as usual: each entry answers one port chooser. Loading a page closes both ports, so use one page at a time. A script must not press **Start** blindly after connecting: the node starts by itself after 350 ms, and the button is **Stop** from then on.

### Writing settings from the page

**Status 2026-12-29: passed on the board**, firmware `9b9faf3`, through `scripts/serial_bridge.py`. The Web Serial interface of the browser and a person at the port chooser are not covered.

| Check | Result |
| --- | --- |
| 10 changes at once, among them a new learning time | Check and write went as frames of 320 and 333 bytes. One new revision, all values read back, 0.2 s. The button stayed locked until the healthy run was confirmed |
| `trigger k` from another client between check and write | "Nothing was written", the plan stayed. The node kept the value of the other client |
| The same change after a new review | Written and read back |
| `trigger k` from another client while the review was open | The review closed and asked for a new one |
| Range and pre-trigger during a monitoring capture | Saved, named as waiting for the next capture. After `acquisition stop` and `start` the note was gone |
| SPI clock during a capture | Write button locked, reason and commands shown |
| Port closed right after the click | "Not confirmed". After connecting again "Nothing was written". The shell confirmed the old value and revision. The plan could then be reviewed again and written |
| `preset machine` afterwards | All 23 settings as before the test |

With the simulated node the page was also looked at with 1440 and 390 pixels width. The Node tests cover what the board could not show: a lost reply after the change had arrived, a value that differs after the write, a refusal of the flash and a pulled cable. An independent review found that a reading already under way could judge a write with old values; this is fixed and tested, and the interrupted write, a range change and a new learning time were repeated on the board afterwards.

### Profile files

**Status 2026-12-29: passed on the board** in the same way, with one node. Saving gave 17 settings and no device ID. A changed copy filled the plan, was written and read back; the saved file brought the earlier values back. A cut-off file and one with a value outside the limits and an unknown setting were refused as a whole. The transfer between two real nodes needs a second board (A1), and the file dialogs of the browser need a person.

### Presets and the support file

**Status 2026-12-29: passed on the board**, firmware `9b9faf3`, in the same way as the profile files.

| Check | Result |
| --- | --- |
| `rail-carbody` from the list, without a capture | 14 values as one revision, read back. The shell shows `lastApplied` and `matches` `rail-carbody`. The button stayed locked until the healthy run was confirmed |
| `rail-bogie` in the first start guide during a capture, measuring range undone | 6 values written. The node kept its ±8 g and names `rail-bogie` as applied last |
| Start after a power cut, from the last step of the guide | Written and read back, the step asks only for the summary then |
| `machine` during a capture | 14 values saved, all wait for the next capture. After `acquisition stop` and `start` the range was in use and the rest waited for the first window |
| Support file | 16 KB, without the device ID, nothing left out |

The first run on the board showed eleven single warnings about waiting values, some with the wrong moment. They now share one line, and it names the moment the node reports.

An independent review found four faults, all fixed: the name of a preset was sent although only an own value was left of it, the shell commands of a partly undone preset could have cost the learned range, the read-back did not cover the values a preset must not change, and an old note stayed on the page. The Node tests cover the plan, the request and the read-back. The code between buttons and plan in the page itself was only tried in the browser then; since 2026-12-30 it has [tests of its own](#automatic-tests-of-the-page).

### Starting and stopping the capture

**Status 2026-12-30: passed on the board**, firmware `20b64c7`, over the shell port and with a second program on the data port. An independent review afterwards found faults in the page, among them a double click that stopped the capture without the question. A second review the same evening read these corrections and found three more: a restart beside a preview or another program ended without a clear word, an open review kept an outdated answer when a capture began, and the buttons did nothing while a preview was opening. All are fixed and covered by the [tests of the page](#automatic-tests-of-the-page). The last rows of the table show them on the board.

| Check | Result |
| --- | --- |
| `acquisition.start` without `deviceId`, or with another one | `badRequest`, `wrongDevice`, nothing started |
| Start, the same again | Owner `autonomous`, epoch 1 both times |
| Stop, the same again | The reply came after 31 ms, once the capture had ended. Repeated: `ok` |
| Stop and start, 20 times in a row | Never `busy`, longest reply 64 ms, one epoch each |
| Learning over a new capture | Went on where it had stopped |
| A program opens the data port during the capture, then stop | Handed over: owner `classic`, same epoch. The capture ended when the program closed the port |
| Start while that program has a monitoring capture | Taken over, same epoch |
| Start while a program has a full-rate capture | `busy`, owner `classic`. Stop left that capture alone |
| Start while a full-rate preview is reserved | `busy`, owner `preview` |
| `acquisition start` and `stop` in the shell | As before |
| Setup page through `scripts/serial_bridge.py` | Started from the guide and from the lower row, stopped after the second click. The capture went on without the page and was found again after connecting |
| All settings afterwards | As before the test |
| An SPI change is under review, then the capture starts (evening) | The page asked the node again: the write button went off, with the reason |
| Preview of the page beside the capture of the node | Capture buttons locked while it opened. Then only **Start a new capture** was locked, with a hint, until the preview stopped |
| **Start a new capture** while a program reads the data port | *No new capture started*, with the reason. **Start capture** worked once the program had closed the port |
| All settings after these three | As before, compared one by one |

Firmware before this change answered `unknownOperation`, and the page then shows the shell commands.

### Data format and data output

**Status 2027-01-01: passed on the board**, firmware `c0e1e6f`, over the shell port and with the setup page through `scripts/serial_bridge.py`. An independent review found no fault in the firmware and four small ones in page, simulator and documentation, which are fixed.

| Check of [`connection.apply`](../xyz-setup-protocol.md#connectionapply) | Result |
| --- | --- |
| Six changes between `raw`, `monitor` and `gsvmulti` over USB and Wi-Fi, among them `gsvmulti` over USB to `monitor` over Wi-Fi in one request | One saved revision each, the shell shows the same values |
| The same request again, an old revision | Same answer without a new revision, `staleRevision` |
| `gsvmulti` with Wi-Fi, another setting in the request, `data.mode` in `apply` | `conflict`, `readOnly`, `readOnly`, nothing changed |
| During the node's own capture | `busy`. The capture went on with the same epoch |
| A preview is reserved | `busy`, reason `capture` |
| A program is connected to the data port without a capture | `busy`, reason `dataPortOpen`. Accepted once the program had closed the port |
| A program measures | `busy`, and its data went on |
| 20 changes in a row | All accepted, at most 151 ms with the reading before each |
| Restart with `raw` and Wi-Fi | Both values and the revision were kept |
| Setup page: both values at once and back; during a capture; beside a program on the data port | Written and read back; locked until **Stop capture**; *Nothing was written* with the reason, then accepted |
| All settings after the requests | As before, compared one by one |

Not tested: a receiver that is connected over Wi-Fi during a change (host test only), and the port chooser of the browser.

### Automatic tests of the page

**Status 2026-12-30: passed**, without the board. `tests/test_xyz_setup_page.mjs` operates the built page in a browser without a window. Only the port chooser is replaced; USB code, frames and checks are those of the page, and the simulated node follows the main rules of the firmware.

- Covered: presets, undo and discard, own values on top of a preset, an unconfirmed, a refused and a repeated write, a change by another program, single settings, a lost cable, another node, the support file, profile files and the first start guide.
- `tests/mutate_xyz_setup_page.mjs` builds 82 deliberate faults into the page code, one at a time. The tests notice all of them. 40 were chosen with the tests; an independent review added 28 of its own, of which the tests first missed 18 real ones. The most important of these are now in the list.
- The tests found a fault in the page. After a lost cable the open review kept saying that the plan was not checked, and the write button stayed locked until the review was opened again. A check that came due while the page was still connecting ended with a script error. The page now asks the node again after a reconnect, and also with the next reading when the node gave no answer or was busy. Until then an earlier check no longer unlocks the write button.

Not covered: the port chooser and the file dialogs, which need a person, the USB preview, the look of the page, and Firefox. The simulated example nodes are only touched in three tests.

### Browser check (open, manual)

**Status 2026-12-18: not done.** Two automated attempts could not choose a port. One browser automation refused Firefox. An embedded browser pane has `navigator.serial`, but `requestPort()` returns `NotFoundError` at once without showing a chooser. The port chooser needs a person.

Do the check in Chrome or Edge with the board running the application, the shell port (`MI_02`) and the data port (`MI_00`) visible, and no terminal or capture script holding either port.

1. Build the page with `python scripts/build_xyz_setup.py` and open `tools/xyz-setup.html` from disk.
2. Select **Connect USB** and choose the shell port. Expect the node's state cells and no new capture: `status` in a shell shows the same owner and epoch as before.
3. Select **Connect USB** again in a fresh tab and choose the data port. Expect the page to close it and ask for the other port.
4. Under **USB preview**, choose **Monitoring** and select **Start preview**. In the chooser, cancel once. Expect "No data port selected." and `status` with no preview.
5. Start again and choose the data port. Expect `Monitoring · Own capture · Epoch N`, then RMS values that change each second and no `frame gaps or CRC errors` note. `status` shows owner `preview` and state `streaming`.
6. Select **Stop preview**. Expect the stale-values message, a released port and an idle node.
7. Repeat steps 5 and 6 with **Full rate**. Expect a rising RAW sample count, no frame gap note and no preview loss in `status`.
8. Start the autonomous capture with `acquisition start` on a second shell or before connecting. Start a monitoring preview and stop it. Expect `Shared capture` in the preview line, and `status` to show the autonomous owner with the same epoch after stop.
9. Start a preview and unplug USB. Expect "Connection lost. The last preview values are stale." Reconnect and check that `status` shows no preview.

Record the browser, its version and the counters from `status` here.

## D3a: shadow frequency-band values

**Status 2026-12-18: passed on the board (firmware `9378a7c`).** The standard build was compared with a build with `CONFIG_XYZ_SHADOW_BANDS=y` ([firmware implementation](../research/band-energy-shadow.md#firmware-implementation)). `spectrum 0`, sensor at rest, 60 s per profile.

| Value | Full rate, off | Full rate, on | Monitoring, off | Monitoring, on |
| --- | --- | --- | --- | --- |
| DSP time, ms/s (mean / max) | 98.6 / 99.1 | 147.3 / 149.3 | 86.9 / 87.6 | 138.1 / 140.8 |
| Of it spectrum, ms/s (share) | 4.7 (4.8 %) | 53.9 (36.6 %) | 1.2 (1.4 %) | 51.8 (37.5 %) |
| Core 1 load | 14.6 % | 19.5 % | 12.9 % | 18.1 % |
| Internal free / largest block | 163 / 124 KB | 163 / 124 KB | 163 / 124 KB | 163 / 124 KB |
| PSRAM free | 5,057 KB | 5,033 KB | 5,057 KB | 5,033 KB |
| Ring peak, of 128 | 2 | 3 | 0 | 0 |
| FIFO / SPI / tag / dropped, `verify` | 0, passed | 0, passed | 0, passed | 0, passed |
| Windows / `shadow_band_windows` | 60 / 0 | 60 / 60 | 61 / 0 | 61 / 61 |
| STATUS data rate | 897.7 B/s | 1,008.6 B/s | 897.8 B/s | 1,008.3 B/s |

- The option costs about 50 ms/s on core 1 (5 points of load), 24 KB of PSRAM (24,588 B static) and 110.8 B/s. The internal heap is unchanged.
- Every complete second carries band values in both profiles.
- `python -B -m scripts.research.band_energy --check-recording` on the full-rate recording with the option on: passed, 60 of 60 windows compared, no missing window, no wrong segment count or value, largest absolute error 6·10⁻⁸ m/s².

## Open points

- F3 on the board, not reachable: an abort in the middle of an NVS write and a power cut during a series of changes (host test only), the boot gate `busy … restoring`, a switch to `output tcp` and `store forget`.
- D3a: a 1 h monitoring run with the option on before the default changes ([further firmware work](../research/band-energy-shadow.md#further-firmware-work)).
- Carry a profile file from one real node to another, with the file dialogs of the browser.
- F4/P1: an autonomous event during an interrupted Wi-Fi link and the preview claim in the browser over Web Serial ([browser check](#browser-check-open-manual)).
- Go through the [first start guide](../xyz-setup.md#first-start) with a board and a person who knocks: copied commands, the time left while learning, the knock test and the state after a reconnect. Only the simulated node was used so far. One point is settled on the board (2026-12-25, firmware `c2df11f`): `acquisition stop` and `acquisition start` pasted together, 10 times 0.2 to 2 s after the last start, were accepted every time and never answered `busy`.
- Use the redesigned setup page with the board: write a plan with the real port chooser.
- Connect the board in each of Chrome, Edge and Firefox on the [setup page](../xyz-setup.md), and choose the data port once. Check in the shell with `status` that no capture started.
- A recording with real rhythm events. It needs a regular impact source at the sensor.
- The Wi-Fi resource test of T2 (TLS on a separate port), before the Wi-Fi path is fixed.
- Mounting and supply of the bench.
- The [stop check of stage A](../firmware/baseline-v2-design.md#9-stages-and-acceptance) needs a steady vibration source.

## Repeat the checks

```powershell
.venv\Scripts\python -B -m unittest discover -s tests
node --test tests/test_xyz_live_events.mjs tests/test_xyz_setup.mjs tests/test_xyz_setup_transport.mjs tests/test_xyz_setup_page.mjs
powershell -ExecutionPolicy Bypass -File scripts\check_setup.ps1
powershell -ExecutionPolicy Bypass -File scripts\check.ps1
```
