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

**Status 2026-12-16: checked with a simulated node. The check on the board is open.**

| Check | Result |
| --- | --- |
| `setup_service_test.cpp` | Passed. Two devices and firmware versions, a build with fewer settings, an unknown, a missing and a failed sensor |
| Shell and JSON agree | Passed. Every value of the JSON reply appears in the text, in the same order |
| Reading changes nothing | Passed. No request, including the refused ones, called a function that starts a capture, changes a setting or writes flash |
| `test_xyz_setup_contract.py` | 9 tests passed |
| Firmware build and format | Passed |

On the board, the write counters, the learned windows and the capture state must stay the same over repeated requests, and a full-rate recording must stay complete while a program polls the status.

## Open points

- The F1 check on the board.
- A recording with real rhythm events. It needs a regular impact source at the sensor.
- The Wi-Fi resource test of T2 (TLS on a separate port), before the Wi-Fi path is fixed.
- Mounting and supply of the bench.
- The [stop check of stage A](../firmware/baseline-v2-design.md#9-stages-and-acceptance) needs a steady vibration source.

## Repeat the checks

```powershell
.venv\Scripts\python -B -m unittest discover -s tests
node --test tests/test_xyz_live_events.mjs
powershell -ExecutionPolicy Bypass -File scripts\check_setup.ps1
powershell -ExecutionPolicy Bypass -File scripts\check.ps1
```
