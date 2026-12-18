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

**Defect found in the baseline.** The 12 browser tests of XYZ Live had failed since `67153cd` (2026-12-14). Neither the pre-push hook nor the CI runs them.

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

**Status 2026-12-18: passed offline with a simulated NVS. Not yet checked on the board.** `apply` followed in [part 2](#f3-part-2-apply-and-activation).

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

## F3, part 2: apply and activation

**Status 2026-12-18: passed offline. Not yet checked on the board.** [`apply`](../xyz-setup-protocol.md#apply), the activation of a whole candidate, `problems`, `presets.*.values`, `read.activation` and the [machine mode](../xyz-setup-protocol.md#long-requests-in-a-frame).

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

## Open points

- F3 parts 1 and 2 on the board: see the [plan](../superpowers/plans/2026-12-16-xyz-setup-und-fehlererkennung.md#f3--profile-atomar-speichern-und-wirkung-nachweisen) for the lists.
- The USB adapter of the setup page does not send frames yet, and the simulated node answers `apply` with `notSupported`.
- Use the redesigned setup page with the board: review a plan and bring it into the node with the copied commands.
- Connect the board in each of Chrome, Edge and Firefox on the [setup page](../xyz-setup.md), and choose the data port once. Check in the shell with `status` that no capture started.
- A recording with real rhythm events. It needs a regular impact source at the sensor.
- The Wi-Fi resource test of T2 (TLS on a separate port), before the Wi-Fi path is fixed.
- Mounting and supply of the bench.
- The [stop check of stage A](../firmware/baseline-v2-design.md#9-stages-and-acceptance) needs a steady vibration source.

## Repeat the checks

```powershell
.venv\Scripts\python -B -m unittest discover -s tests
node --test tests/test_xyz_live_events.mjs tests/test_xyz_setup.mjs tests/test_xyz_setup_transport.mjs
powershell -ExecutionPolicy Bypass -File scripts\check_setup.ps1
powershell -ExecutionPolicy Bypass -File scripts\check.ps1
```
