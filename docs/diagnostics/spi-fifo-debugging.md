# SPI and FIFO tag fault debugging

This page covers the IIS3DWB fault reported on 2026-12-04. The page has five parts: the analysis, the diagnostic commands in the firmware, a step-by-step procedure, how to read the results, and a hardware test plan.

**Status (2026-12-04):** the diagnostics ran on the failing board with INT1 disconnected. The results are in [section 9](#9-board-results-2026-12-04). They rule out DMA. They also show that the sensor does not reset: it receives an unintended write. The leading hypothesis is now an interrupted chip-select line (H7). The scope and logic analyser measurements in section 7 are still open.

## 1. Symptom

The failure follows the same pattern each time:

1. After an ESP reboot, `WHO_AM_I` reads `0x7B` and the first register check passes.
2. The live viewer connects and a capture starts. Data arrives for a fraction of a second.
3. The capture stops with a FIFO tag error. Examples:
   - `tag=0x00 slot=0 expected=1 entry=5`
   - `tag=0xFF slot=3 expected=2 entry=22`
   - once a tag error at slot 0, entry 23
4. Every later start fails the register check with `SPI clock check error=0x108 mismatches=768`. `0x108` is `ESP_ERR_INVALID_RESPONSE`.
5. Only an ESP reboot gives one more short capture.

The fault occurs at 5, 3 and 1 MHz, in both `poll` and `dma` mode. With INT1 disconnected, the capture runs longer but fails the same way.

## 2. Analysis

### 2.1 Proven from code, datasheet and history

- **768 is exactly three registers times 256 rounds.** The old check read four registers 256 times each: `WHO_AM_I` (expected `0x7B`), `CTRL3_C` (`0x44`), `FIFO_CTRL3` (`0x0A`) and `INT1_CTRL` (`0x08`) (`main/iis3dwb.cpp` at `568cb3b`, lines 87-104). `WHO_AM_I` has the same value after reset. The other three differ from their reset values `0x04`, `0x00` and `0x00`. These are listed in [DS12569, table 8, page 26](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=26) and [page 33](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=33). So 768 means the three configured registers failed in **every** round, while `WHO_AM_I` passed in every round.
- **SPI transport works after the fault.** 256 of 256 `WHO_AM_I` reads came back right. A marginal clock or a bad MISO line would scatter mismatches across all four registers, and the counts would not be exactly 3 × 256.
- **The configuration is lost until the ESP reboots.** The firmware writes the sensor configuration only once, in `init()` at boot (`568cb3b`, lines 136-145). It never reads it back. Each session only reconnects and checks (`set_clock`, lines 176-187). Nothing re-applies the configuration after it is lost, so every later start fails. A reboot runs `init()` again, which explains the one extra short capture.
- **The firmware does not reset the sensor.** At `568cb3b` the only write to `CTRL3_C` is `0x44`, at init. `SW_RESET` and `BOOT` are never set. During a session the firmware only writes `FIFO_CTRL4`.
- **The burst read is correct for the datasheet.** The burst starts at `FIFO_DATA_OUT_TAG` (78h). The address wraps from `FIFO_DATA_OUT_Z_H` back to the tag automatically ([AN5444, page 35](../referenz/pdf/ST_AN5444_IIS3DWB.pdf#page=35)). The tag check requires `TAG_SENSOR = 0x02`, odd parity and a continuous slot sequence (`validate_and_unpack_fifo_block`).
- **The `poll` mode never excluded DMA.** `poll` uses `spi_device_polling_transmit` on a bus initialised with `SPI_DMA_CH_AUTO`. ESP-IDF moves the payload of such a polling transaction by DMA as well. Its documentation lists "Polling Transaction via DMA" separately from "via CPU" (ESP-IDF v6.0 SPI master, transfer speed). So "fails in poll and DMA mode" does not rule DMA out. The new `nodma` mode does (section 3.4).
- **The driver code did not change since the stable test.** `main/iis3dwb.cpp` and `main/iis3dwb.hpp` are byte-identical between `72c7738` (stable 1 h DMA test) and `568cb3b`. See section 2.3.
- **The same binary passed on this board earlier the same day.** On 2026-12-04, `568cb3b` recorded 30 s at full rate (803,200 samples, 0 errors) and 240 s in the monitoring profile (0 errors). The fault appeared later, after the sensor mount had been tapped.

### 2.2 Hypotheses, not proven

| # | Hypothesis | Supports it | Against it, or open |
| --- | --- | --- | --- |
| H1 | **The sensor resets (power-on reset) during the capture**, from a short VDD/VDDIO or GND interruption. A loose contact after tapping the mount is one possible cause. | 768 = all configured registers at reset value, `WHO_AM_I` fine. Tags `0x00` and `0xFF` fit a FIFO that was cleared to bypass mode, or a MISO line that is not driven during the 10 ms boot ([AN5444, page 6](../referenz/pdf/ST_AN5444_IIS3DWB.pdf#page=6)). The same firmware passed earlier the same day. | Not measured. A software reset gives the same register picture ([AN5444, page 20](../referenz/pdf/ST_AN5444_IIS3DWB.pdf#page=20)). Only a scope on VDD can tell. |
| H2 | **The supply is marginal under load.** SPI bursts at 416 Hz plus INT1 switching pull the sensor supply below its reset threshold. | The fault always follows a capture start. Without INT1 (less switching load) the capture lasts longer. | Not measured. The same load ran for 1 h on `72c7738`, and for 4.5 min earlier today. |
| H3 | **INT1 is high while the sensor powers up.** [DS12569, page 4](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=4) requires INT1 to be 0 or unconnected at power-up. If the sensor browns out while INT1 is high, it may restart in an undefined state. | Fits the INT1 observation. | INT1 is the sensor's own output, and the ESP pin is an input without pull. Needs a check of the INT1 level during a supply dip. |
| H4 | **An SPI write is corrupted** (SCK glitch, crosstalk) and changes a register. | Possible in principle. | One corrupted write changes one register, not three at once to their exact reset values. During a session the firmware writes only `FIFO_CTRL4`. Unlikely. |
| H5 | **DMA corrupts the burst.** | None. | Polling mode fails too, but it also uses DMA (section 2.1). DMA does not explain the lost configuration. A `nodma` run settles it. |
| H6 | **A firmware regression since the 1 h test.** | Not none: `-O2` and ESP-DSP came in `e2caf2e`. | The driver is unchanged. The same binary passed earlier today. A/B tests settle it (section 2.3). |

H1 explained the most observations before the board tests. The board results in section 9 contradict it: after the fault, the register picture is not a reset. A seventh hypothesis replaces it:

| # | Hypothesis | Supports it | Open |
| --- | --- | --- | --- |
| H7 | **Chip select is briefly inactive at the sensor during a burst.** Possible causes are a loose contact on the CS wire or the adapter, or coupling onto CS. While CS is high, the sensor does not drive MISO (`0xFF`) and its FIFO does not advance. When CS goes low again inside the same transfer, the sensor takes the next byte as a new command. MOSI is low during a read, so that byte is a write to 00h, and the following zero bytes go to 00h-12h with auto-increment. The write of `0x00` to `CTRL3_C` (12h) clears `IF_INC`, so the run ends there. | All board results in section 9: registers 00h-12h are zero and `CTRL10_C` (19h) is untouched; `0xFF` gaps with the FIFO entry delivered again; DMA and clock make no difference; the fault followed a tap on the mount. | Not measured on the bus. A logic analyser on CS at the sensor pin settles it (section 7, test 2). |

### 2.3 History since the stable 1 h test

Commits that touched `main/` or `sdkconfig.defaults` after the stable DMA test:

| Commit | Change | Effect on the SPI path |
| --- | --- | --- |
| `72c7738` | FIFO burst by DMA with double buffer, core 1 load. 1 h DMA test without errors | Baseline |
| `e2caf2e` | Global `-O2`, resampler with ESP-DSP | Changes timing and code layout. The driver source is unchanged |
| `ea77a45` | Renames `unpack` to `validate_and_unpack_fifo_block` | Comment and name only |
| `7d427a4` | Impact rhythm monitoring | Processing only |
| `568cb3b` | Monitoring profile, scratch block, `retain_raw` | Processing and data port. The burst path is unchanged |

Suggested A/B builds on the failing setup, newest first: `568cb3b`, `7d427a4`, `e2caf2e`, `72c7738`. If `72c7738` fails the same way on today's hardware, the cause is not in the firmware history.

## 3. What the diagnostic firmware adds

Branch `diag/spi-fifo-debugging`. Every SPI access, including the ones the shell asks for, runs in the capture task. The shell posts a request, the capture task runs it between sessions, and the shell then reads the stored result under a mutex. While a capture starts or records, the shell answers `busy stop the capture first`.

The data path is unchanged except for one 448-byte copy of each good burst into internal RAM. This copy is needed because the DMA buffer of the previous burst is already being refilled when the next burst fails. The USB protocols and the live view are unchanged.

### 3.1 Register table and read-back

`main/iis3dwb.cpp` has a table of 22 registers. Each entry has the name, the address, the expected value, the reset value from [DS12569, table 8](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=26), a compare mask and a kind:

- **config:** compared with its expected value. Bits that the datasheet marks "must be set to 0" are compared, because they read back what was written. Self-clearing bits are masked out:
  - `BOOT` and `SW_RESET` in `CTRL3_C`, mask `0x7E` ([page 33](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=33))
  - `RST_COUNTER_BDR` in `COUNTER_BDR_REG1`, mask `0xBF` ([page 30](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=30))
  - `FIFO_CTRL4` is expected as `0x06` while the FIFO records and as `0x00` otherwise.
- **fixed:** `WHO_AM_I`.
- **status:** `STATUS_REG`, `FIFO_STATUS1` and `FIFO_STATUS2`. They are shown, never compared. Reading `FIFO_STATUS2` clears `FIFO_OVR_LATCHED` and `COUNTER_BDR_IA` ([page 41](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=41)). The normal FIFO status read in the capture loop does the same.
- **trim:** `INTERNAL_FREQ_FINE`, compared with the value read at configuration.

A dump never reads `FIFO_DATA_OUT` (78h), because that would consume FIFO entries. It never reads `ALL_INT_SRC` or `WAKE_UP_SRC` either, because those clear on read.

`configure()` now writes each register and reads it back. A difference stops the configuration and is kept as the last write error. At boot, the firmware configures at 1 MHz and only then switches to the capture clock.

### 3.2 Automatic dumps

| Point | When |
| --- | --- |
| `before_init` | At boot, at 1 MHz, after `WHO_AM_I`, before any write. After an ESP-only reboot the sensor still holds the configuration of the previous run. Reset values here mean the sensor itself was reset or power-cycled. |
| `after_init` | After the configuration at boot, or after `sensor reset` |
| `before_fifo_enable` | Each session, after the register check |
| `after_fifo_enable` | Each session, right after `FIFO_CTRL4 = 0x06` |
| `after_error` | After a failed register check or session. Any DMA burst in flight is finished first, and the dump runs before the FIFO is set back to bypass mode. |
| `after_fifo_disable` | Each session, after `FIFO_CTRL4 = 0x00` |
| `manual` | `spi regs` |
| `after_reset` | Right after `SW_RESET`, before the configuration |

Each point keeps its latest dump. It is stored with the session number, the time and the driver result.

### 3.3 Error classes

Every error that ends a session is stored with a class, the ESP-IDF error code, the session and the time. The register dump taken after it gets a class of its own, `dump after it`.

| Class | Meaning |
| --- | --- |
| `spi_transport` | Driver error, wrong `WHO_AM_I`, or every register reads the same byte (typically `0x00` or `0xFF`) |
| `register_config` | Configured registers differ, but not as a complete reset pattern. The register check failed and the sensor still answers. |
| `sensor_reset_suspected` | Three or more configured registers differ, and every one of them holds exactly its reset value. `WHO_AM_I` is correct. |
| `fifo` | Overrun, stall or impossible FIFO level |
| `tag_sequence` | Bad tag, parity or slot sequence in a burst |
| `dma` | A DMA burst did not complete within 10 ms |

`sensor_reset_suspected` means that the registers look like a reset. It does not prove that the sensor actually reset.

### 3.4 Burst modes

`spi poll|dma|nodma` selects the mode for the next capture.

- `dma` queues each burst for DMA.
- `poll` waits in a polling call. The payload still moves by DMA.
- `nodma` reinitialises SPI2 with `SPI_DMA_DISABLED`. Without DMA, ESP-IDF limits a transaction to 64 bytes. The firmware therefore reads each burst as seven reads of nine FIFO entries (63 bytes) and one read of one entry. Each read starts again at 78h. The sensor delivers the next FIFO entry for each read.

### 3.5 Tag fault record

The first tag error of a session stores:

- the bad burst and the last burst that passed the check, both 448 bytes
- the entry index, the byte offset, the tag, the slot and the expected slot
- the FIFO level read before the burst, and the DMA buffer slot
- the burst mode, the time since FIFO enable, and the good samples before the fault
- how many bytes from the bad offset to the end of the burst are `0x00` or `0xFF`, and whether all of them are

The record stays readable after the session ends, until the next tag error.

## 4. Shell commands

| Command | What it does |
| --- | --- |
| `spi regs` | Reads all 22 registers now. Shows name, address, value read, expected value, reset value and the result. `MISMATCH, reset value` means the register holds its reset value. |
| `spi check` | Runs the register check (4 registers × 256 reads) at the clock for the next capture, without starting a capture. Shows the actual clock, the mismatches per register, the first values received per register with their counts, the first and last bad read, the duration and the driver result. |
| `sensor diag` | Shows the state, the last session (mode, clock, run time, samples, bursts, last FIFO level, error counters), the last error with its class, the tag fault summary, the last check, the last write error and a summary of every stored dump. |
| `sensor dump <point>` | Shows one stored dump as a full table. Points: `before_init`, `after_init`, `before_fifo_enable`, `after_fifo_enable`, `after_error`, `after_fifo_disable`, `manual`, `after_reset`. |
| `sensor burst bad` / `sensor burst good` | Hex dump of the bad burst, with the first bad entry marked, or of the previous good burst. Each line is one FIFO entry: tag, then X, Y and Z (low byte first). |
| `sensor reset` | Software reset at 1 MHz as in [AN5444, page 20](../referenz/pdf/ST_AN5444_IIS3DWB.pdf#page=20). Power down, set `SW_RESET`, poll until it clears. Then a dump, the configuration with read-back, a switch to the capture clock, another dump and the register check. It clears a failed FIFO stop, and it turns `unavailable` into `idle` on success. It only runs when you type it. |
| `sensor sentinel on\|off` | Sets `CTRL10_C` (19h) to `0x20` (timestamp counter on, not batched in the FIFO) or back to 0, and applies it with `sensor reset`. A reset clears the sentinel. A run of zero writes from 00h stops at 12h and leaves it set. |
| `spi poll\|dma\|nodma` | Burst mode for the next capture |

If the sensor setup fails at boot, the capture task now stays alive in the `unavailable` state. You can still run `spi regs`, `spi check`, `sensor diag` and `sensor reset`.

## 5. Procedure

Use a terminal on the shell port (MI_02). Close the live view between steps, because it starts a new capture whenever the board is idle.

1. Flash `diag/spi-fifo-debugging`.
2. Run `sensor diag`. Check `init ESP_OK` and the `before_init` dump.
   - **Expected:** right after a power-up, `before_init` shows reset values.
   - **Clue:** after an ESP-only reboot, reset values in `before_init` mean the sensor was reset or power-cycled before the ESP restarted.
3. Run `spi regs`. **Expected:** every configured register `ok`.
4. Run `spi check`. **Expected:** `0 mismatches`.
5. Start a capture:
   - with the live view, or
   - with `python scripts\capture_xyz.py record COM11 diag.xyz --seconds 60`
   Wait for the failure, then close the live view or stop the recorder.
6. Run `sensor diag`. Note:
   - the error class and the `dump after it` class
   - the time from FIFO enable to the fault, and the good samples before it
   - the tag fault line `from the offset: ...`
7. Run `sensor burst bad` and `sensor burst good`. Keep both outputs.
8. Run `sensor dump after_error` and `sensor dump after_fifo_enable`.
9. Run `spi check`. Note which values each register returned.
10. Run `sensor reset`. Note `After SW_RESET` (it must be 0) and the check result.
11. Start a capture again and see whether it fails again, and after how long.
12. Run `sensor sentinel on`, then repeat steps 5-8. Look at `CTRL10_C` in the `after_error` dump.
13. Repeat steps 5-10 with `spi nodma` at 5 MHz. Do not use `nodma` at 1 MHz: without DMA, 1 MHz is too slow to keep up with 26.7 kHz. The FIFO fills up (level 505 of 512 in the test) and the sequence breaks for that reason alone.
14. Copy every output into the test log in section 9.

## 6. Interpreting the results

| Observation | Points to |
| --- | --- |
| `after_error` is `sensor_reset_suspected`, and `spi check` reads the reset values `0x04`, `0x00`, `0x00` in every round | The sensor lost its whole configuration at once: a reset (H1, H2, H3). A scope on VDD shows whether it was a power-on reset. |
| `before_init` after an ESP-only reboot shows reset values | The sensor was reset before the ESP rebooted. This supports H1/H2. |
| `spi check` mismatches scatter across registers and values, and drop at a lower clock | Signal integrity on SCK or MISO, not a reset (H4) |
| `register_config` with one register changed | A single corrupted write (H4) |
| `spi_transport`, all registers `0xFF` | MISO not driven: no supply, CS not reaching the sensor, or the sensor is booting |
| `spi_transport`, all registers `0x00` | MISO held low, or the sensor has no supply while MISO is pulled down |
| Tag fault `all 0x00` from the offset | The sensor stopped delivering FIFO data mid-burst. This fits a FIFO cleared by a reset. |
| Tag fault `all 0xFF` from the offset | MISO stopped being driven mid-burst. This fits a supply loss or a sensor in boot. |
| Tag fault with mixed bytes after the offset | Bit errors on the bus, or a mismatch between FIFO content and read position. Compare with the FIFO level before the burst. |
| The fault also happens in `nodma` mode | DMA is not the cause (H5 ruled out) |
| `sensor reset` restores a working capture until the next fault | The fault happens again after a clean configuration. Look at the hardware. |
| `after_error`: 00h-12h are zero, `PIN_CTRL` reads `0x00` instead of `0x3F`, `CTRL3_C` reads `0x00` instead of `0x04`, the sentinel in `CTRL10_C` is still set | Not a reset. The sensor received a write to 00h with auto-increment (H7). |
| `after_error`: every configured register at its reset value, `PIN_CTRL` `0x3F`, `CTRL3_C` `0x04`, the sentinel cleared | Reset or power loss (H1, H2) |
| Tag fault with a run of `0xFF` to the end of a transaction, and the next read delivers the same FIFO entry again | The sensor was deselected during the read (H7) |
| After `sensor reset` the capture runs for a long time | The fault may have been a one-off event. Repeat the stress test. |

The classifier counts `PIN_CTRL 0x00` and `CTRL3_C 0x00` as plain mismatches. That is why a zero-write run shows as `register_config`, not as `sensor_reset_suspected`.

Do not treat `sensor_reset_suspected` as proof of a power-on reset. The register picture of a power-on reset and of a software reset is the same. Only a measurement of VDD separates them.

## 7. Hardware test plan

None of these tests has been run yet.

With the board results, test 2 comes first.

1. **Supply on a scope.** Probe VDD and VDDIO at the sensor board pins, ground at the sensor board GND, not at the XIAO. Trigger on a dip below 3.0 V, or on the CS falling edge of the first burst. Look for dips or dropouts at the moment of the tag fault. Tap the mount while you measure.
2. **Logic analyser on CS, SCK, MOSI, MISO, plus INT1.** Capture at least 50 MS/s at 5 MHz. Record one good burst and the bad burst: trigger on the session start and stop when the capture ends.
   - Check that CS stays low for the whole burst.
   - Check the SCK edges for glitches.
   - Check whether MISO goes constant `0x00` or `0xFF` at the bad offset.
   - Compare the decoded bytes with `sensor burst bad`.
3. **INT1 level at power-up.** Probe INT1 together with VDD during a power-up and during a provoked dip. INT1 must be low while VDD rises ([DS12569, page 4](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=4)).
4. **Wiring, ground and decoupling.**
   - Check every jumper of the STEVAL-MKI208V1 / STEVAL-MKIGIBV2 stack for tight contact, especially VDD, VDDIO and GND.
   - Measure the resistance from XIAO 3V3 to sensor VDD and from XIAO GND to sensor GND, while you move the cables.
   - Confirm the decoupling capacitors on the adapter are fitted.
   - Keep 5 V and VBUS away from the sensor, as the [wiring table](../hardware/verdrahtung.md) requires.
5. **A/B against older firmware.** Flash `72c7738` on the same hardware and wiring. If it fails the same way, the cause is not in the firmware history.
6. **Real no-DMA test.** Run `spi nodma` with `spi clock 1`. If the fault still happens, neither DMA nor the clock is the cause.
7. **Reset recovery.** After a fault, run `sensor reset` and start again. Record how long each capture lasts until the next fault. A falling duration, or faults that follow taps, point to a mechanical contact.

## 8. Changes and test results

Changes:

| File | What changed |
| --- | --- |
| `main/iis3dwb.cpp` / `.hpp` | Register table, dump and summary, detailed register check, configuration with read-back at 1 MHz, software reset, `nodma` bus with 63-byte reads, last write error |
| `main/sensor_diag.hpp` | Diagnostics types, error classes, request and lock API |
| `main/xyz_capture.cpp` / `.hpp` | Dumps at six points, error classes, tag fault record with both bursts, requests served in the capture task, capture task stays alive after a failed setup, `BurstMode` |
| `main/shell_commands.cpp` / `.hpp` | `spi regs`, `spi check`, `spi nodma`, `sensor diag\|dump\|burst\|reset\|sentinel`. Reply buffer 4 KB, text buffer 3.5 KB |

Test results (2026-12-04, host only):

- `idf.py build` for ESP-IDF v6.0.2 with `-Werror`: passes.
- clang-format 20 check on `main/`: passes.
- Python tests: 38 run, 15 skipped because numpy is not installed, 0 failures.
- Node live view test and the monitoring host check: pass.
- Board: see section 9.

## 9. Board results (2026-12-04)

Setup: the failing board on the bench, firmware `diag/spi-fifo-debugging`, **INT1 disconnected**. Without INT1 the capture task polls the FIFO every 4 ms. Captures were started with `capture_xyz.py record COM11 ... --seconds 60`. Every run stopped at its first tag error.

### 9.1 Boot

The ESP was restarted by the flasher. The sensor stayed powered.

- `before_init`: `WHO_AM_I` `0x7B`. Every register from 00h to 12h reads `0x00`, including `PIN_CTRL` (reset value `0x3F`) and `CTRL3_C` (reset value `0x04`). The sensor kept this state from the last fault before the ESP restart. It is not the reset state.
- `after_init`: every configured register is correct except `PIN_CTRL`, which the firmware never writes. It stays `0x00`, so the stricter init now reports `ESP_ERR_INVALID_RESPONSE` and the state is `unavailable`. The old firmware did not check this and started anyway.
- `sensor reset`: after `SW_RESET`, every configured register holds its datasheet reset value, including `PIN_CTRL 0x3F` and `CTRL3_C 0x04`. After the configuration there are 0 mismatches. The register check has 0 of 1024 bad reads at 5 MHz.

### 9.2 Captures

| Run | Mode | Fault after | Bad burst | Registers after the fault |
| --- | --- | --- | --- | --- |
| 1 | `dma`, 5 MHz | 89.6 ms, 2304 good samples | Entry 24 turns to `0x00` at byte 171, inside the entry. All 273 bytes from the bad tag (entry 25, offset 175) are `0x00`. FIFO level before the burst: 79 | 00h-12h all `0x00`, including `PIN_CTRL` and `CTRL3_C`. `WHO_AM_I` correct |
| 2 | `dma`, 5 MHz, sentinel on | 994.7 ms, 26432 good samples | All 133 bytes from entry 45 (offset 315) are `0xFF`. FIFO level 93 | 00h-12h all `0x00`. **`CTRL10_C` still `0x20`** |
| 3 | `nodma`, 1 MHz | 41.3 ms | Sequence break at entry 12 | All registers correct. FIFO level 505 before the burst: too slow, see step 13 in section 5. Not the fault under study |
| 4 | `nodma`, 5 MHz, sentinel on | 178.4 ms, 4672 good samples | `0xFF` from byte 104 to the end of that 63-byte read (entries 15-17). The next read delivers entry 14 again (`14 FE 04 D8 FA …`) | All registers correct, sentinel `0x20` |
| 5 | `dma`, 5 MHz, sentinel on, **CS wire replaced** | 877.1 ms, 23296 good samples | Entry 43 turns to `0x00` at byte 303, inside the entry. All 140 bytes from entry 44 are `0x00`. FIFO level 93 | 00h-12h all `0x00`, sentinel `0x20`. The same pattern as runs 1 and 2 |

Run 5 followed a replacement of the CS jumper wire while the board stayed powered. The user had found nothing wrong with the old wire.

After each fault, `spi check` and every later read were clean. `WHO_AM_I` never failed.

### 9.3 What the results prove

- **DMA is not the cause.** Run 4 used a bus without a DMA channel and failed after 178 ms.
- **The sensor does not reset.** A reset sets `PIN_CTRL` to `0x3F`, `CTRL3_C` to `0x04` and `CTRL10_C` to `0x00`. That is what `SW_RESET` produced in 9.1. After the faults in runs 1 and 2, the first two read `0x00` and the sentinel stayed `0x20`.
- **The sensor received writes it was never sent.** 00h-12h are zero, and the registers above 12h are untouched. Zero bytes written from 00h with auto-increment produce exactly this, because the write of `0x00` to `CTRL3_C` clears `IF_INC` and stops the run. The firmware never writes 00h-06h, and it writes nothing during a burst.
- **The sensor dropped out of a read and the FIFO did not advance** (run 4). MISO went high for the rest of the transaction, and the same entry came back in the next read.
- **INT1 is not involved.** Every run had INT1 disconnected.

### 9.4 Conclusion

The faults match a chip-select line that is briefly inactive at the sensor in the middle of a transfer (H7):

- If CS stays high until the end of the frame, the read returns `0xFF` and the register contents stay intact (run 4).
- If CS returns low inside the frame, the sensor parses the following zero bits as a write to 00h and clears 00h-12h (runs 1 and 2). This also explains the original report: the tags `0x00` and `0xFF`, then exactly 768 mismatches at every later start, until an ESP reboot wrote the configuration again.

This conclusion rests on register and data patterns, not on a bus measurement.

Run 5 shows that the CS jumper wire itself is not the cause. The sensor still sees CS rise above its input threshold during a burst. Remaining paths, none of them measured:

- **Contacts.** The CS contacts on the STEVAL-MKIGIBV2 adapter and at the sensor board connector.
- **Ground.** An intermittent or high-resistance ground between the XIAO and the sensor. The sensor then sees CS relative to a shifted or floating ground. If its ground opens, it can also be powered through the protection diodes of its I/O pins. Either way, CS appears high, and the sensor does not reset. This fits the missing reset, and the sensitivity to tapping.
- **VDDIO.** The input thresholds scale with VDDIO. A sagging VDDIO moves the CS threshold.
- **Crosstalk.** SCK switching at 5 MHz next to CS.

The next step is a logic analyser or a scope on CS, SCK, MISO and GND, probed at the sensor pins and referenced to the XIAO ground, triggered on a CS rising edge while a burst is running (section 7, test 2). Measure the voltage between the sensor GND and the XIAO GND during a capture at the same time. An ESP-side cause is unlikely, because the fault is the same with DMA and without, and at 5 MHz in both modes, but a CS glitch at the ESP pin is only excluded by probing both ends of the wire.
