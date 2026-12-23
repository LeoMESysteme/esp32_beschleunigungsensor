# SPI and FIFO tag fault debugging

[Project overview](../../README.md) · [Data path: why INT1 is off](../firmware/datenpfad-und-verarbeitung.md#why-int1-is-off) · [INT1 hypothesis](usb-rohdaten-int1-hypothese.md) · [Wiring](../hardware/verdrahtung.md) · [Troubleshooting](../glossar-fehlersuche.md#troubleshooting)

From the afternoon of 2026-12-04 to 2026-12-09, full-rate recordings stopped with a FIFO tag error, mostly within a second. This page explains the fault, its trigger, the proof and the fix, and keeps the complete log of 173 bench runs below.

**Status: fixed on 2026-12-09.** The trigger is the INT1 output of the IIS3DWB. The firmware on `main` keeps it off and reads the FIFO on a timer. A one-hour recording passed without an error. Why the output disturbs the SPI transfer inside the sensor is still unknown.

![Time until the fault or the end of each run on a logarithmic scale. With the INT1 output on, 150 of 164 runs failed, mostly within a second; nine of them are not drawn, because their length was not recorded. The 14 clean ones had little or no USB traffic. With the output off, all 9 runs were clean, the last one for one hour.](../assets/spi-fault-runs.svg)

## In short

| Question | Answer |
| --- | --- |
| **What happened?** | In the middle of an SPI burst the sensor lost its place. It sent `0xFF`, zeros, its own register map or data shifted by a bit. The next tag byte was wrong and the recording stopped. Often its configuration registers read zero afterwards. |
| **What triggers it?** | The INT1 output of the sensor, when it switches back during a burst. That happens where the FIFO level falls below the watermark, a few entries into the burst. |
| **How do we know?** | With the output on, every alternating run failed within 0.25 s. With it off, all were clean on the same bench, minutes apart ([runs 161-171](#165-int1-on-against-int1-off-runs-161-171)). |
| **Does an open INT1 wire help?** | No. The output switches inside the sensor even with nothing connected. That is why INT1 looked innocent for days. |
| **What is the fix?** | `INT1_CTRL` = `0x00`, and the FIFO read after a 4 ms wait instead of an interrupt. Commit `b102318`. |
| **What does it cost?** | The oldest sample waits longer in the FIFO, and there is less room for delays ([numbers](../firmware/datenpfad-und-verarbeitung.md#24-why-int1-is-off)). |

## If you see a tag error today

A tag error on the current firmware is a **new** fault, because the known trigger is off.

1. Read the reason: `status` on the shell shows the counters and a text such as `tag=0x00 slot=0 expected=1 entry=5`.
2. Check that the output is really off. Every capture start reads `INT1_CTRL` back and compares it with `0x00`. A mismatch appears as `SPI range/clock check error`, not as a tag error.
3. Check supply, ground and the four SPI wires against the [wiring table](../hardware/verdrahtung.md).
4. Note the entry number over several runs. A fixed entry points to the FIFO level, a random one to the wiring.
5. For register dumps and a scope trigger, use the diagnostic firmware on branch `diag/quiet-burst` ([its commands](#4-shell-commands)). It is kept for reference and not merged.

## The decisive runs

| Runs | Test | Result | What it showed |
| --- | --- | --- | --- |
| [4](#92-captures) | Burst without DMA | failed | DMA is not the cause |
| [1, 2, 5](#93-what-the-results-prove) | Registers after the fault, in runs 2 and 5 with a marker in `CTRL10_C` | `00h` to `12h` zero, marker intact | The sensor did not reset. It took read clocks for a write starting at `00h` |
| [19, 20](#105-oscilloscope) | Oscilloscope on CS, SCK and MISO | CS stays low, register map inside the burst | The sensor restarts the frame by itself, at the adapter the bus looks clean |
| [31-92](#122-series-overview) | Resistors, adapter, ground wire, XIAO, breadboard, USB cable swapped in turn | 62 of 62 failed | No single part of the bench is the cause |
| [96-100](#142-self-test-without-host-traffic-runs-96-100) | No program on the PC reads the ports | 5 of 5 clean, 30 s each | USB traffic makes the fault likely |
| [110-113](#145-usb-load-on-the-shell-port-runs-110-113) | USB load on the shell port only | 3 of 3 failed, clean without load | The raw data path is not needed |
| [123-128, 130, 131](#153-results-with-the-gate-firmware) | USB sending blocked during bursts | failed | The overlap itself is not the mechanism |
| [155-160](#164-spi-clock-runs-155-160) | SPI at 2.5 and 10 MHz | fault moves from entry 7-9 to entry 4 | The place follows the FIFO level, not time or byte count |
| [161-171](#165-int1-on-against-int1-off-runs-161-171) | INT1 output on and off, alternating | on: 4 of 4 failed, off: 7 of 7 clean | **The INT1 output is the trigger** |
| [173](#166-long-captures-runs-172-and-173) | Fixed firmware, full rate, 1 h | 96,335,808 samples, no error | The fix holds |

**Why the place moves.** A burst reads 64 entries while the sensor keeps adding one every 37.5 µs. At 5 MHz each entry read lowers the level by 0.70. Starting at about 66 entries, the level falls below the watermark of 64 at about entry 4, exactly where most faults sat. A slower clock lowers the level more slowly, so the fault comes later in the burst.

**Why USB load mattered.** Traffic and extra work change how long the task needs from the interrupt to the burst. That shifts the FIFO level at the start and with it the moment in the burst at which INT1 switches back.

## What remains unknown

- **The mechanism inside the sensor.** Its output driver may disturb the SPI input electrically, or the INT1 logic may interfere with the SPI interface. No measurement separates the two.
- **Why it started on 2026-12-04.** The same bench recorded clean data with INT1 in use until about 14:35 that day. No change found explains it.
- **The signals at the sensor pins.** CS, SCK and VDD were only measured at the adapter, with 15 cm ground leads.
- **ST's view.** No ST errata sheet on this is known here. A [community report](https://community.st.com/mems-sensors-48/errata-sheet-for-iis3dwb-3139) describes the same remedy; its content was not verified here.
- **A second test was never run:** moving the watermark to see whether the fault moves with it ([hypothesis page](usb-rohdaten-int1-hypothese.md#second-test-does-the-fault-move)).

INT1 can only return, for lower latency, once the mechanism is understood ([catalogue](../firmware/optimierungen.md#int1-back)).

## How the explanation changed

Several explanations were plausible at the time and turned out wrong. The log keeps them, so read a conclusion there together with this table.

| Date | Runs | Explanation at that time | What became of it |
| --- | --- | --- | --- |
| 2026-12-04 | – | The sensor resets, or its supply is marginal | Refuted: the registers do not show a reset (runs 1-5) |
| 2026-12-04 | [1-30](#9-board-results-2026-12-04) | CS is briefly inactive at the sensor, a contact or ground problem | Not confirmed: no CS pulse on the scope. INT1 was wrongly ruled out, because only its wire was open |
| 2026-12-09 | [31-95](#12-board-results-2026-12-09-runs-31-95) | By elimination, the PC and its supply | Refuted the same day: clean on the same PC without traffic |
| 2026-12-09 | [96-120](#14-board-results-2026-12-09-afternoon-runs-96-120) | USB traffic during the bursts | Half right: traffic makes the fault likely but is not the trigger |
| 2026-12-09 | [121-160](#15-usb-gate-test-2026-12-09-evening-runs-121-138) | USB transfers or chip activity overlap the burst | Refuted: blocking them did not help |
| 2026-12-09 | [161-173](#16-quiet-bursts-spi-clock-and-int1-runs-139-172-2026-12-09-evening) | **The INT1 output switches during the burst** | Confirmed and fixed |

<details>
<summary>The status notes of 2026-12-04 and 2026-12-09 in full, newest first</summary>

**Status (2026-12-09, late evening):** The trigger is the INT1 output of the IIS3DWB. With `INT1_CTRL` = `0x00` and the FIFO read on a 4 ms timer, every run was clean, including full raw captures and monitoring under heavy shell load, while every alternating run with INT1 on failed ([section 16](#16-quiet-bursts-spi-clock-and-int1-runs-139-172-2026-12-09-evening)). The fault sits where the FIFO level falls below the watermark during a burst, as predicted in the [INT1 hypothesis](usb-rohdaten-int1-hypothese.md). Quiet bursts did not help. The fix is on branch `fix/int1-timed-fifo` and passed a 1-hour acceptance capture (run 173).

**Status (2026-12-09, evening):** A diagnostic USB gate kept every USB IN transfer out of the SPI bursts, but the fault stayed, so that overlap is not the mechanism ([section 15](#15-usb-gate-test-2026-12-09-evening-runs-121-138)). The gate firmware failed far more often than `ebdeb2d` even with the gate off, which points to a fault that reacts to small changes in what the chip does around a burst. The gate code is kept apart on the branch `diag/usb-gate`.

**Status (2026-12-09, afternoon):** Runs 96-120 in [section 14](#14-board-results-2026-12-09-afternoon-runs-96-120) narrow the trigger down to **USB traffic during the SPI bursts**. An autonomous self-test with no host traffic ran 5 × 30 s clean on the same PC and bench. Monitoring captures run clean, full raw captures fail within about 1 s. Monitoring captures fail too as soon as the shell port carries about 150 kB/s of `help` replies. The older build `ea77a45` fails in full captures as well, so a firmware regression after `ea77a45` is unlikely, and the raw data path is not the cause. A 100 nF film capacitor across VDD and GND at the adapter does not help. The mechanism (electrical coupling or an interaction inside the ESP32-S3) and the reason why the bench ran clean until the afternoon of 2026-12-04 are still open. The remaining options are in [section 14.8](#148-remaining-options).

**Status (2026-12-09, morning):** 65 more board runs (31-95) are recorded in [section 12](#12-board-results-2026-12-09-runs-31-95). Every run failed. Together with the swaps of 2026-12-04 (sensor board, ribbon cable), the fault has now survived a change of every part on the bench except the PC and the mains outlet: a new adapter, a new XIAO, a rebuilt breadboard with new jumpers, series resistors, an extra ground wire, another USB cable and PC port, nearby devices switched off, and the old `568cb3b` build. The median time to the fault per series is 123-228 ms, against 117 ms on 2026-12-04. Some faults are not a frame restart at 00h but a clean 1-bit shift of the byte stream. By elimination, the PC and its USB supply and ground path are the main remaining suspect. This is not proven. Firmware older than `568cb3b` has not been tested on today's hardware. Section 2.1 is corrected: the clean captures of 2026-12-04 came from builds older than `568cb3b`. The remaining options are in [section 13](#13-remaining-options).

**Status (2026-12-04, end of day):** 30 board runs and one oscilloscope session are recorded in [section 9](#9-board-results-2026-12-04) and [section 10](#10-board-results-runs-6-30-and-oscilloscope-2026-12-04). INT1 was disconnected in all of them. They prove that the sensor starts a new SPI frame at register 00h in the middle of a burst, while CS stays low at the adapter. DMA, pad D3, the sensor's I2C interface, the ribbon cable, the sensor chip and the pad drive strength are ruled out. SPI mode 3 does not fix the fault, but it roughly triples the time to the fault. The cause is not found yet. Work resumes on 2026-12-09 with the list in [section 11](#11-next-steps-from-2026-12-09).

</details>

## The log

Everything below was written during the search and is kept as it was, with later corrections marked. "Now", "open" and "next" refer to the date of the section. The commands exist only in the diagnostic firmware.

| Sections | Content |
| --- | --- |
| [1](#1-symptom), [2](#2-analysis) | Symptom and first analysis, 2026-12-04 |
| [3](#3-what-the-diagnostic-firmware-adds) to [7](#7-hardware-test-plan) | Diagnostic firmware: dumps, commands, procedure, how to read the results, test plan |
| [8](#8-changes-and-test-results) | Changes and host tests |
| [9](#9-board-results-2026-12-04), [10](#10-board-results-runs-6-30-and-oscilloscope-2026-12-04) | Runs 1-30 and the oscilloscope, 2026-12-04 |
| [11](#11-next-steps-from-2026-12-09), [13](#13-remaining-options) | Plans of that time, superseded |
| [12](#12-board-results-2026-12-09-runs-31-95), [14](#14-board-results-2026-12-09-afternoon-runs-96-120), [15](#15-usb-gate-test-2026-12-09-evening-runs-121-138) | Runs 31-138, 2026-12-09 |
| [16](#16-quiet-bursts-spi-clock-and-int1-runs-139-172-2026-12-09-evening) | Runs 139-173, the solution |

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
- **The board passed earlier the same day, but not with `568cb3b`.** *Corrected on 2026-12-09.* This bullet used to say that the same binary, `568cb3b`, passed on this board earlier on 2026-12-04. That is not verified. `568cb3b` was committed on 2026-12-04 at 16:20:47 +01:00 (`git log -1 --format=%ci 568cb3b`). The verified clean captures are older: four 30 s captures at 10:38-10:40 local time at 5 and 10 MHz, in `poll` and `dma` mode, with INT1 working and 0 errors (one of them is the 803,200-sample capture cited here before), and clean runs of about 60 s until about 14:35 local time. They came from earlier builds of the stage3 line. Which commit or working tree each build contained is not recorded. The 240 s run in the monitoring profile cited here before is not in the verified record, so its build is not known either. Section 12.8 lists the verified captures. The 16:24 build of `568cb3b` failed on the current setup on 2026-12-09 (runs 93-95, section 12.7). The fault appeared later, after the power had been unplugged and the ribbon cable had been disconnected from the sensor board. The setup sits on a breadboard; there is no mount. Before this, it ran stable. Since then, every capture fails.

### 2.2 Hypotheses, not proven

| # | Hypothesis | Supports it | Against it, or open |
| --- | --- | --- | --- |
| H1 | **The sensor resets (power-on reset) during the capture**, from a short VDD/VDDIO or GND interruption. A poor contact after the power and the ribbon cable were unplugged and reconnected is one possible cause. | 768 = all configured registers at reset value, `WHO_AM_I` fine. Tags `0x00` and `0xFF` fit a FIFO that was cleared to bypass mode, or a MISO line that is not driven during the 10 ms boot ([AN5444, page 6](../referenz/pdf/ST_AN5444_IIS3DWB.pdf#page=6)). The same firmware passed earlier the same day. | Not measured. A software reset gives the same register picture ([AN5444, page 20](../referenz/pdf/ST_AN5444_IIS3DWB.pdf#page=20)). Only a scope on VDD can tell. |
| H2 | **The supply is marginal under load.** SPI bursts at 416 Hz plus INT1 switching pull the sensor supply below its reset threshold. | The fault always follows a capture start. Without INT1 (less switching load) the capture lasts longer. | Not measured. The same load ran for 1 h on `72c7738`, and for 4.5 min earlier today. |
| H3 | **INT1 is high while the sensor powers up.** [DS12569, page 4](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=4) requires INT1 to be 0 or unconnected at power-up. If the sensor browns out while INT1 is high, it may restart in an undefined state. | Fits the INT1 observation. | INT1 is the sensor's own output, and the ESP pin is an input without pull. Needs a check of the INT1 level during a supply dip. |
| H4 | **An SPI write is corrupted** (SCK glitch, crosstalk) and changes a register. | Possible in principle. | One corrupted write changes one register, not three at once to their exact reset values. During a session the firmware writes only `FIFO_CTRL4`. Unlikely. |
| H5 | **DMA corrupts the burst.** | None. | Polling mode fails too, but it also uses DMA (section 2.1). DMA does not explain the lost configuration. A `nodma` run settles it. |
| H6 | **A firmware regression since the 1 h test.** | Not none: `-O2` and ESP-DSP came in `e2caf2e`. | The driver is unchanged. The same binary passed earlier today. A/B tests settle it (section 2.3). |

**Correction (2026-12-09):** H1, H2 and H6 above cite clean runs of the same firmware earlier on 2026-12-04. Those runs came from builds older than `568cb3b` (section 2.1). The "4.5 min" in H2 is not in the verified record.

H1 explained the most observations before the board tests. The board results in section 9 contradict it: after the fault, the register picture is not a reset. A seventh hypothesis replaces it:

| # | Hypothesis | Supports it | Open |
| --- | --- | --- | --- |
| H7 | **Chip select is briefly inactive at the sensor during a burst.** Possible causes are a loose contact on the CS wire or the adapter, or coupling onto CS. While CS is high, the sensor does not drive MISO (`0xFF`) and its FIFO does not advance. When CS goes low again inside the same transfer, the sensor takes the next byte as a new command. MOSI is low during a read, so that byte is a write to 00h, and the following zero bytes go to 00h-12h with auto-increment. The write of `0x00` to `CTRL3_C` (12h) clears `IF_INC`, so the run ends there. | All board results in section 9: registers 00h-12h are zero and `CTRL10_C` (19h) is untouched; `0xFF` gaps with the FIFO entry delivered again; DMA and clock make no difference; the fault began after the power and the ribbon cable were unplugged and reconnected. | At the adapter, CS does **not** go high during the fault (section 10.5). The sensor side of R3 is not measured. |

**Status after runs 6-30 (section 10):** the frame restart at 00h is proven. A CS high pulse at the adapter is not: a scope at `JP2/19` saw none during a fault. H7 in its original form, CS high at the adapter, is therefore unlikely. CS may still be disturbed between the adapter and the sensor pin. The sensor may also be reacting to a ground or input disturbance instead of CS. H6, a firmware change, is still open. Section 10.7 lists what is ruled out and what remains.

**Status after runs 31-95 (section 12):** the fault stayed through a new adapter, a new XIAO, a rebuilt breadboard, series resistors, an extra ground wire, another USB cable and port, and the old `568cb3b` build. A contact problem in the wiring (H7 via a loose contact) is therefore unlikely. Some faults now show a 1-bit shift of the byte stream while the FIFO keeps advancing. The cause of both pictures is still open. The current list is in [section 12.9](#129-what-is-proven-ruled-out-and-still-open).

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

*These functions are not on `main`.* Branch `diag/spi-fifo-debugging`. Every SPI access, including the ones the shell asks for, runs in the capture task. The shell posts a request, the capture task runs it between sessions, and the shell then reads the stored result under a mutex. While a capture starts or records, the shell answers `busy stop the capture first`.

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
| `spi drive 0..3` | Pad drive strength of SCK, MOSI and CS for the next capture. Default 2 |
| `spi cs d3\|d4` | CS on pad D3 (GPIO4, default) or pad D4 (GPIO5) for the next capture. With CS on D4, pad D3 becomes the scope trigger output (section 4.2) |
| `spi mode 0\|3` | SPI mode for the next capture. Default 0. In mode 3, SCK idles high. Result in section 10.4 |
| `sensor i2c on\|off` | `off` sets `I2C_disable` (`CTRL4_C` = `0x04`) and resets the sensor. `configure()` and the expected-register table follow the setting. `on` clears it again, also with a reset |
| `sensor selftest <runs> <s>` | Arms an autonomous self-test for the next boot: 1-20 sessions of 1-600 s each, with the current CS pin. The result is kept in NVS. See section 4.3 |
| `sensor selftest` | Shows the stored self-test result, one line per session: samples, tag errors, error kind, verdict and whether the sensor reset before the session succeeded |

If the sensor setup fails at boot, the capture task now stays alive in the `unavailable` state. You can still run `spi regs`, `spi check`, `sensor diag` and `sensor reset`.

`spi drive`, `spi cs`, `spi mode` and `sensor i2c` were added in the evening of 2026-12-04 and committed on 2026-12-09 in `b1485eb`.

### 4.1 After a reboot with CS on D4

The `spi` settings are lost at every reboot, and the firmware starts with CS on D3. With the CS wire on D4, the init at boot then fails with `ESP_ERR_NOT_FOUND`. Run these two commands after every reboot:

```text
spi cs d4
sensor reset
```

### 4.2 Scope trigger on pad D3

When CS is on D4, the firmware configures pad D3 (GPIO4) as an output and sets it low at the start of each capture. It drives D3 high as soon as a burst fails the tag check. Connect D3 to a scope channel (CH4) or to EXT TRIG.

D3 goes high only after the DMA of the faulty burst has finished. By then the firmware has already started the next burst. On the scope, the faulty burst is therefore the one **before** the burst that is running at the trigger point.

### 4.3 Autonomous self-test

The self-test runs captures without a host, so the board can run from a power bank or with the USB ports closed. It was added on 2026-12-09 to separate the PC from the bench (section 14.2).

1. Type `sensor selftest 5 30` on the shell. The firmware stores the plan and the current CS pin in NVS.
2. Reboot the board, or power it from another supply. At boot, the capture task clears the plan first, so a crash cannot repeat it, and then runs the sessions.
3. Each session starts with `sensor reset` and runs the monitoring profile for the set time. Tag, parity and sequence checks stay on. A fault ends the session as in a normal capture, and the next session starts with a new reset.
4. The user LED (GPIO21) blinks at 2 Hz while the test runs and goes off at the end.
5. Reconnect and type `sensor selftest` to read the result. The result is written after every session, so a power loss keeps the sessions already done.

The self-test does not need the USB ports. The data port sends nothing while no host has it open.

## 5. Procedure

Use a terminal on the shell port (MI_02). Close the live view between steps, because it starts a new capture whenever the board is idle.

1. Flash `diag/spi-fifo-debugging`.
2. Run `sensor diag`. Check `init ESP_OK` and the `before_init` dump. If the CS wire is on D4, run `spi cs d4` and `sensor reset` first (section 4.1).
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

*Superseded on 2026-12-09 by the fix. Tests that were not run are listed in [section 13](#13-remaining-options).*

**Status (2026-12-04):** test 2 was run with an oscilloscope instead of a logic analyser, probed at the adapter instead of at the sensor pins (section 10.5). Part of test 4 was run: doubled wires and a new ribbon cable (section 10.2). The other tests are open. [Section 11](#11-next-steps-from-2026-12-09) sets the order for the next session and replaces the order below.

**Update (2026-12-09):** test 1 was run in part: VDD on the scope at `JP1/1`, with 15 cm ground leads, not at the sensor pins (section 12.5). Test 4 was extended: a new adapter, a second ground wire and a rebuilt breadboard (section 12). Test 5 was run with `568cb3b` only, not with `72c7738` (section 12.7).

1. **Supply on a scope.** Probe VDD and VDDIO at the sensor board pins, ground at the sensor board GND, not at the XIAO. Trigger on a dip below 3.0 V, or on the CS falling edge of the first burst. Look for dips or dropouts at the moment of the tag fault. Move the ribbon cable and the breadboard wires while you measure.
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
7. **Reset recovery.** After a fault, run `sensor reset` and start again. Record how long each capture lasts until the next fault. A falling duration, or faults that follow moving the cable or the wires, point to a mechanical contact.

## 8. Changes and test results

Changes:

| File | What changed |
| --- | --- |
| `main/iis3dwb.cpp` / `.hpp` | Register table, dump and summary, detailed register check, configuration with read-back at 1 MHz, software reset, `nodma` bus with 63-byte reads, last write error |
| `main/sensor_diag.hpp` | Diagnostics types, error classes, request and lock API |
| `main/xyz_capture.cpp` / `.hpp` | Dumps at six points, error classes, tag fault record with both bursts, requests served in the capture task, capture task stays alive after a failed setup, `BurstMode` |
| `main/shell_commands.cpp` / `.hpp` | `spi regs`, `spi check`, `spi nodma`, `sensor diag\|dump\|burst\|reset\|sentinel`. Reply buffer 4 KB, text buffer 3.5 KB |
| `main/iis3dwb.cpp` / `.hpp`, `main/xyz_capture.cpp` / `.hpp`, `main/shell_commands.cpp` (2026-12-04 evening, committed on 2026-12-09 in `b1485eb`) | `spi drive 0..3`, `spi cs d3\|d4`, `spi mode 0\|3`, `sensor i2c on\|off`, scope trigger output on pad D3 (section 4) |

Test results (2026-12-04, host only):

- `idf.py build` for ESP-IDF v6.0.2 with `-Werror`: passes.
- clang-format 20 check on `main/`: passes.
- Python tests: 38 run, 15 skipped because numpy is not installed, 0 failures.
- Node live view test and the monitoring host check: pass.
- Board: see sections 9 and 10.

## 9. Board results (2026-12-04)

Setup: the failing board on the breadboard, firmware `diag/spi-fifo-debugging`, **INT1 disconnected**, CS on pad D3 (GPIO4). Without INT1 the capture task polls the FIFO every 4 ms. Captures were started with `capture_xyz.py record COM11 ... --seconds 60`. Every run stopped at its first tag error.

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

Run 5 followed a replacement of the CS jumper wire while the board stayed powered. Nothing wrong had been found with the old wire.

After each fault, `spi check` and every later read were clean. `WHO_AM_I` never failed.

### 9.3 What the results prove

- **DMA is not the cause.** Run 4 used a bus without a DMA channel and failed after 178 ms.
- **The sensor does not reset.** A reset sets `PIN_CTRL` to `0x3F`, `CTRL3_C` to `0x04` and `CTRL10_C` to `0x00`. That is what `SW_RESET` produced in 9.1. After the faults in runs 1 and 2, the first two read `0x00` and the sentinel stayed `0x20`.
- **The sensor received writes it was never sent.** 00h-12h are zero, and the registers above 12h are untouched. Zero bytes written from 00h with auto-increment produce exactly this, because the write of `0x00` to `CTRL3_C` clears `IF_INC` and stops the run. The firmware never writes 00h-06h, and it writes nothing during a burst.
- **The sensor dropped out of a read and the FIFO did not advance** (run 4). MISO went high for the rest of the transaction, and the same entry came back in the next read.
- **INT1 is not involved.** Every run had INT1 disconnected. *Corrected on 2026-12-09: wrong. Only the wire was open. The output inside the sensor kept switching and is the trigger ([section 16.5](#165-int1-on-against-int1-off-runs-161-171)).*

### 9.4 Conclusion

**Update:** this was the conclusion after run 5. Section 10 measured CS at the adapter and found no high pulse during a fault. Read this section together with section 10.7.

The faults match a chip-select line that is briefly inactive at the sensor in the middle of a transfer (H7):

- If CS stays high until the end of the frame, the read returns `0xFF` and the register contents stay intact (run 4).
- If CS returns low inside the frame, the sensor parses the following zero bits as a write to 00h and clears 00h-12h (runs 1 and 2). This also explains the original report: the tags `0x00` and `0xFF`, then exactly 768 mismatches at every later start, until an ESP reboot wrote the configuration again.

This conclusion rests on register and data patterns, not on a bus measurement.

Run 5 shows that the CS jumper wire itself is not the cause. The sensor still sees CS rise above its input threshold during a burst. Remaining paths, none of them measured:

- **Contacts.** The CS contacts on the STEVAL-MKIGIBV2 adapter and at the sensor board connector.
- **Ground.** An intermittent or high-resistance ground between the XIAO and the sensor. The sensor then sees CS relative to a shifted or floating ground. If its ground opens, it can also be powered through the protection diodes of its I/O pins. Either way, CS appears high, and the sensor does not reset. This fits the missing reset, and the onset after the power and the ribbon cable were reconnected.
- **VDDIO.** The input thresholds scale with VDDIO. A sagging VDDIO moves the CS threshold.
- **Crosstalk.** SCK switching at 5 MHz next to CS.

The next step is a logic analyser or a scope on CS, SCK, MISO and GND, probed at the sensor pins and referenced to the XIAO ground, triggered on a CS rising edge while a burst is running (section 7, test 2). Measure the voltage between the sensor GND and the XIAO GND during a capture at the same time. An ESP-side cause is unlikely, because the fault is the same with DMA and without, and at 5 MHz in both modes, but a CS glitch at the ESP pin is only excluded by probing both ends of the wire.

## 10. Board results: runs 6-30 and oscilloscope (2026-12-04)

### 10.1 Setup

- The same setup on the breadboard. The firmware is `diag/spi-fifo-debugging` with the uncommitted additions from section 4, built and flashed.
- **INT1 (D1 / GPIO2) was disconnected in every run.**
- `dma` at 5 MHz unless noted.
- CS was on pad D3 (GPIO4) in runs 6-11 and on pad D4 (GPIO5) from run 12 on. The move to D4 is a diagnostic change. The [wiring table](../hardware/verdrahtung.md) still shows D3.
- "Zero-write pattern" below means the picture of runs 1, 2 and 5: the burst turns to `0xFF` and/or `0x00` from the fault offset, and registers 00h-12h read zero afterwards. Where the sentinel was on, `CTRL10_C` kept `0x20`.

### 10.2 Runs 6-20

| Run | Change | Fault after | Bad burst and registers |
| --- | --- | --- | --- |
| 6 | CS and GND wires doubled | 162 ms | Zero-write pattern |
| 7 | VDDIO wire doubled, ribbon cable reseated | 274 ms | Zero-write pattern |
| 8 | `spi drive 2` (default) | 255 ms | Not recorded |
| 9 | `spi drive 0` | 1104 ms | Not recorded |
| 10 | New ribbon cable | 79.5 ms | Before the run, the sensor came up with its true reset values. Mixed data after the fault offset (bit slip or address jump). Registers intact |
| 11 | Second IIS3DWB sensor board | 19.8 ms | Zero-write pattern |
| 12 | CS moved to pad D4 (GPIO5) | 929 ms | Zero-write pattern. **Pad D3 ruled out** |
| 13 | I2C enabled (default), CS on D4 | 299 ms | Not recorded |
| 14 | `sensor i2c off`, `CTRL4_C` read back `0x04` | 147 ms | Not recorded. **I2C interface ruled out** |
| 15 | Scope attached, CS on D4, I2C off | 1038 ms after FIFO enable, 433 good bursts | `0xFF` from byte 49 to about byte 300, then only `0x00`. Registers 00h-12h zero afterwards |
| 16 | Scope attached | 56 ms | `0xFF` from byte 315 |
| 17 | Scope attached | 41.6 ms | `0xFF` from byte 196 |
| 18 | Probe grounds fixed (section 10.5) | 211.7 ms | `0xFF` from byte 266 |
| 19 | CS glitch trigger on the scope (section 10.5) | 51 ms | `0xFF` from byte 147 |
| 20 | D3 scope trigger | 209 ms, 86 bursts. FIFO level 88 before the burst | Tag `0x00` at entry 37 (byte 259). The sensor's register map, shifted by 4 bits (section 10.6). **Registers intact** afterwards |

### 10.3 Drive strength comparison

Twelve runs alternated between `spi drive 0` and `spi drive 3`, CS on D4. Time from FIFO enable to the fault, in ms:

| Drive | Runs | Mean | Median |
| --- | --- | --- | --- |
| 0 | 54.7, 8.9, 273.2, 227.1, 256.8, 19.4 | 140 | 141 |
| 3 | 179.5, 28.4, 41.2, 7.4, 322.8, 213.8 | 132 | 110 |

There is no measurable difference. The spread within each group, 7 to 323 ms, is far larger than the difference between them. The long run 9 at drive 0 was therefore not an effect of the drive strength. Whether the drive setting actually changed the edge rate was **not** checked on the scope.

### 10.4 SPI mode 3 (runs 21-30)

Setup: CS on D4, `spi drive 2`, 5 MHz, `dma`, I2C enabled (the default after a reboot), sentinel off, D3 scope trigger armed, then `spi mode 3`. The register check in mode 3 had 0 mismatches in 256 rounds.

Time to the fault, in ms: 569.2, 117.5, 205.5, 674.4, 553.7, 189.5, 82.5, 643.7, 588.8, 45.5.

| SPI mode | Runs | Mean | Median |
| --- | --- | --- | --- |
| 0 (the 12 drive runs of section 10.3, same hardware) | 12 | 136 ms | 117 ms |
| 3 | 10 | 367 ms | 380 ms |

Mann-Whitney U = 91 of 120, one-sided permutation test p ≈ 0.02.

All 10 mode 3 faults were of the zero-write type. The `dump after it` class was `register_config`, and the burst turned to `0xFF` and/or `0x00` from the fault offset. None showed the shifted register read of run 20.

- **Proven:** mode 3 does not fix the fault. It failed in every run.
- **Suggestive, not proven:** mode 3 roughly triples the time to the fault. With p ≈ 0.02 on small samples, this hints that the SCK idle level or the edge timing plays a role.
- Mode 0 stays the default.

The I2C and sentinel settings of the drive runs are not recorded in this log, so the two groups may differ in more than the SPI mode.

### 10.5 Oscilloscope

**Setup.** R&S RTB2004 with RT-ZP03 10:1 probes, all probed at the STEVAL-MKIGIBV2 adapter:

| Channel | Signal | Probe point |
| --- | --- | --- |
| CH1 | CS | `JP2/19` |
| CH2 | SCK | `JP2/20` |
| CH3 | MISO | `JP2/22` |
| CH4 | D3 scope trigger (section 4.2) | XIAO pad D3 |
| Ground | GND | `JP2/13` |

**Probe grounding.** Two mistakes happened on the way, and both are worth avoiding:

- At first the probes had no ground connection. The spring tips touched nothing. The traces showed large ringing that was not real.
- Then the crocodile ground clips were briefly put on the signals. This shorted CS, SCK and MISO to earth through the scope. The XIAO browned out and rebooted. A full check afterwards found the sensor and the board unharmed: the 256-round check had 0 mismatches, and all 22 registers were correct.

Correct setup: hook tip on the signal, crocodile ground clip on the GND wire at `JP2/13`. The scope ground is earth, so a ground clip on any signal shorts it.

**A good burst at 200 ns/div, with proper ground:**

| Signal | Measured at the adapter | Datasheet limit, VDD_IO = 3.3 V |
| --- | --- | --- |
| SCK | Clean 5 MHz square wave, about 3.2 V | |
| SCK overshoot | About +4.5 V at the edges | Vin max VDD_IO + 0.3 V = 3.6 V ([DS12569, page 9](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=9)) |
| SCK undershoot | About −1.0 to −1.3 V, settles within about 50 ns | Vin min −0.3 V ([DS12569, page 9](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=9)) |
| CS | Crosstalk spikes of about ±0.5 V (at most about 0.65 V) at every SCK edge | VIL max 0.3 × VDD_IO = 0.99 V, VIH min 0.7 × VDD_IO = 2.31 V ([DS12569, page 6](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=6)) |
| MISO | Clean | |

As measured, the SCK overshoot and undershoot exceed the absolute maximum input range. The CS crosstalk stays below VIL. Caveat: these values were measured at the adapter, not at the sensor pins, with probe ground leads of about 15 cm. Long ground leads add ringing of their own, so the true amplitudes at the pins are not known.

**Glitch trigger on CS (run 19).** Pulse-width trigger on CH1, positive pulse shorter than 2 µs, level 1.2 V, Normal mode, Single. It did **not** trigger during the fault. The setting was validated by switching the trigger source to SCK, where it triggered. Result: at the adapter, there was no CS high pulse above 1.2 V and shorter than 2 µs during the fault. The 1.2 V level is well below VIH, so the trigger was more sensitive than the sensor input.

**D3-triggered capture (run 20).** The faulty burst is visible:

- CS stays low through the whole burst. Only the crosstalk band is visible.
- MISO shows dense data, then about 190 µs of sparse single pulses, then dense data again. The sparse pulses still reach the full 3.3 V, so the sensor drives MISO.
- The timing matches bytes 259-378 of the bad burst: 119 bytes × 8 bits at 5 MHz is 190 µs.
- At 1 µs/div, SCK is regular, with no visible missing or extra clock. The exact edge of the fault could not be pinpointed. The uncertainty is about ±30 µs.

### 10.6 Run 20: the register map inside the FIFO burst

From byte 259 the bad burst holds the sensor's register map, shifted by 4 bits. Shifted back, the bytes give these values, in address order:

| Address | Register | Value shifted back |
| --- | --- | --- |
| 02h | `PIN_CTRL` | `0x3F` |
| 07h | `FIFO_CTRL1` | `0x40` |
| 09h | `FIFO_CTRL3` | `0x0A` |
| 0Ah | `FIFO_CTRL4` | `0x06` |
| 0Dh | `INT1_CTRL` | `0x08` |
| 0Fh | `WHO_AM_I` | `0x7B` |
| 10h | `CTRL1_XL` | `0xA0` |
| 12h | `CTRL3_C` | `0x44` |

Every value is correct for a recording sensor. From byte 378 (259 + 119, that is 77h bytes later, when the auto-increment reaches 78h `FIFO_DATA_OUT_TAG`), FIFO data resumes, still shifted by 4 bits. The registers were intact after the fault.

So in run 20 the sensor started a new **read** frame at 00h in the middle of the burst and streamed its registers with auto-increment. In the zero-write runs it started a **write** frame at 00h instead.

### 10.7 What is proven, ruled out and still open

**Update (2026-12-09):** this list is the state after run 30. Several remaining suspects below were swapped on 2026-12-09. The current list is in [section 12.9](#129-what-is-proven-ruled-out-and-still-open).

**Proven:**

- The sensor internally starts a new SPI frame at register address 00h in the middle of a burst, while CS stays low at the adapter (runs 19 and 20, section 10.5).
- Taken as a write, the new frame writes zeros from 00h with auto-increment until the zero written to `CTRL3_C` (12h) clears `IF_INC`. The sentinel in `CTRL10_C` survives, so this is not a reset. MISO then floats: `0xFF`, decaying to `0x00` (runs 1, 2, 5, 15).
- Taken as a read, the new frame streams the register map with a 4-bit offset (run 20).

**Ruled out:**

| Suspect | Evidence |
| --- | --- |
| DMA | Run 4, `nodma` |
| Pad D3 / GPIO4 | Runs 12-30, CS on D4 |
| The sensor's I2C interface | Runs 14 and 15, `I2C_disable` set and read back |
| Ribbon cable | Run 10 and later, new cable |
| Sensor chip | Run 11, second sensor board |
| Pad drive strength | Section 10.3, statistically. The edge rate was not verified |
| CS jumper wire | Run 5, replaced |
| INT1 | Disconnected in all runs. *Wrong, corrected on 2026-12-09: the output in the sensor was on (section 16.5)* |
| SPI mode 0 as the sole cause | Section 10.4: mode 3 fails too |

**Remaining suspects, none of them measured:**

- Signal integrity on the sensor side of the ribbon cable. On the STEVAL-MKI208V1, CS runs through R3 (33 Ω) and SCK through R4 (33 Ω) ([ST schematic, page 1](../referenz/pdf/ST_STEVAL-MKI208V1K_Schaltplaene.pdf#page=1)).
- A ground offset at the sensor board.
- SCK overshoot and undershoot injecting current through the sensor's input ESD diodes (section 10.5).
- The STEVAL-MKIGIBV2 adapter.
- The XIAO.
- The USB supply or ground after the re-plug.
- A firmware change since the stable test (H6).

**Open questions:**

- Why did run 20 start a read frame, while the other runs started write frames?

## 11. Next steps from 2026-12-09

*Superseded by the fix. Kept for the recipes and for what was done in which form.*

Work through these steps in order. Record each run as a new row in section 10, numbered from run 31.

**Status (2026-12-09):** runs 31-95 are recorded in [section 12](#12-board-results-2026-12-09-runs-31-95), not in section 10. Steps 2, 3, 6 and 7 were done in part or in a changed form, as marked below. Steps 4, 5 and 8 are open. The remaining options are in [section 13](#13-remaining-options). The steps below are kept as they were planned.

**Standard run.** On the shell port (MI_02), after every reboot:

```text
spi cs d4
sensor reset
```

Start a capture on the data port. COM11 was the data port on the bench PC. Check the port numbers with [USB interfaces](../usb-schnittstellen.md#2-recognise-the-ports).

```powershell
python scripts\capture_xyz.py record COM11 run31.xyz --seconds 60
```

After the fault, run `sensor diag`, `sensor burst bad` and `sensor dump after_error`. Record the time to the fault, the fault offset, the pattern (zero-write or shifted read) and the registers afterwards.

1. **SPI mode 3. Done:** runs 21-30, section 10.4. Mode 3 does not fix the fault, but it roughly triples the time to the fault. Keep mode 0 as the default.
2. **A/B: last known-stable firmware on today's hardware.** This separates hardware from firmware.
   - **Done in part on 2026-12-09:** the 16:24 build of `568cb3b` from the stage3 worktree, flashed unchanged with esptool, failed in all three runs (runs 93-95, section 12.7). `72c7738` was not tested.
   - *Corrected on 2026-12-09:* the clean captures of 2026-12-04 came from builds older than `568cb3b` (section 2.1). The planned text read: `568cb3b` passed on this board earlier on 2026-12-04: 30 s at full rate and 240 s in the monitoring profile, 0 errors. `72c7738` passed the 1 h DMA test.
   - Build an old commit in its own worktree. This leaves the diagnostic worktree and its uncommitted changes alone:

     ```powershell
     git worktree add ..\esp32-s3_stevalmki_project-ab 568cb3b
     cd ..\esp32-s3_stevalmki_project-ab
     . C:\Espressif\tools\Microsoft.v6.0.2.PowerShell_profile.ps1 *> $null; idf.py -p COM5 build flash
     ```

   - The old firmware has CS fixed on GPIO4. **Move the CS wire back to pad D3** for this test. It has no D3 trigger, no `sensor reset` and no diagnostic commands. After a fault, only an ESP reboot restores the configuration.
   - Run three 60 s captures. Watch the `tag` counter in `status`.
   - If `568cb3b` fails, repeat with `72c7738`. If both fail, the cause is in the hardware.
   - Afterwards, move CS back to D4 and flash the diagnostic firmware again from its own worktree.
3. **150 Ω series resistors at the XIAO** in SCK (D8), MOSI (D10) and CS (D4). Do not put one in MISO. Then do 10 standard runs and compare the times to the fault with section 10.4. Look at SCK on the scope again (section 10.5).
   - **Done with 100 Ω on 2026-12-09:** series A, runs 31-40, CS on D4 (section 12.3). The fault stayed. The resistors stayed in for series B-D. SCK was not looked at on the scope again, so the edge rate is not measured.
4. **Bypass the green adapter.** Wire the XIAO directly to J1 of the blue STEVAL-MKI208V1 with short wires. The J1 contacts come from the [wiring table](../hardware/verdrahtung.md):

   | Signal | XIAO | J1 |
   | --- | --- | --- |
   | VDD | `3V3` | 1 |
   | GND | `GND` | 2 |
   | VDDIO | `3V3` | 3 |
   | MISO | D9 | 4 |
   | MOSI | D10 | 6 |
   | SCK | D8 | 8 |
   | CS | D4 | 10 |

   Then do 10 standard runs.

   **Not done.** The adapter was replaced with a new STEVAL-MKIGIBV2 instead (series B, runs 41-50, section 12.4). The fault stayed.
5. **Probe CS at the sensor side of R3, using the D3 trigger.** **Not done.** To find that side, power off and use a continuity meter. The pad with 0 Ω to `JP2/19` is the connector side. The pad with 33 Ω is the sensor side. Probe the sensor side with the recipe in section 11.1.
6. **Improve the ground.**
   - Add several extra GND wires.
   - Run each signal next to a GND wire.
   - Use short jumpers.

   Then do 10 standard runs.

   **Done in part on 2026-12-09:** a second GND wire from the XIAO to the adapter (series C, runs 53-62), then a complete rebuild on a new breadboard with new short jumpers (series E, runs 73-82). Signals were not run next to GND wires. The fault stayed.
7. **Swap the XIAO and check the supply.**
   - Fit another XIAO. **Done on 2026-12-09:** series D, runs 63-72. The fault stayed.
   - Put VDD at the blue board on CH4 (AC, 50 mV/div). Move the D3 trigger to EXT TRIG. **Done in a changed form:** VDD at `JP1/1` on CH3 (AC, 100 mV/div), D3 trigger on CH4 (run 51, section 12.5). Probe ground pickup dominated the result.
   - Try another USB port or a powered hub. **Done in part:** another USB cable on another PC port (series F, runs 83-92). The fault stayed. A powered hub was not tried.
8. **Lower the SPI clock as a rate test:** `spi clock 2.5`, then standard runs. **Not done.**

### 11.1 Scope recipe for the D3 trigger

1. Connect the probes as in section 10.5. Put the tip hook on the signal and the crocodile ground clip on the GND wire at `JP2/13`. Never put a ground clip on a signal.
2. Set CH4 (D3) to DC, 1 V/div. Set the trigger to edge, rising, 1.5 V, source CH4, Normal mode.
3. Set 200 µs/div. Move the trigger point to the right edge of the screen (horizontal position about −1 ms), so the screen shows the time before the trigger.
4. Press Single and start a standard run.
5. After the trigger, zoom in. The faulty burst is the one **before** the burst running at the trigger point (section 4.2).
6. Hide CH2 (SCK) to see MISO and CS under the SCK band.

## 12. Board results 2026-12-09: runs 31-95

### 12.1 Setup and method

- Firmware `diag/spi-fifo-debugging` at `b1485eb`, except runs 93-95 (section 12.7).
- SPI2 at 5 MHz, mode 0, `dma`, a burst of 64 FIFO entries (448 bytes), `spi drive 2`.
- Each run: `sensor reset`, then `capture_xyz.py record ... --seconds 30`. The capture stops at the first FIFO tag error. The runs are 30 s, not 60 s as planned in section 11. Every run failed long before 30 s.
- **INT1 open** in every run unless noted.
- The same PC in every run, and the same PC as on 2026-12-04.
- "Fault after" is the time from FIFO enable to the first tag error, in ms.
- **Zero-write:** registers 00h-12h read zero after the fault. The `dump after it` class is `register_config`. This is the picture of runs 1, 2 and 5 (section 9).
- **Intact:** the registers are intact after the fault. The `dump after it` class is `none`.

Reference: the 12 mode 0 runs of section 10.3 on 2026-12-04, median 117 ms, mean 136 ms.

### 12.2 Series overview

Each series keeps the changes of the series before it, unless its setup says otherwise.

| Series | Runs | Setup |
| --- | --- | --- |
| A | 31-40 | 100 Ω series resistors at the XIAO in SCK (D8), MOSI (D10) and CS (D4 / GPIO5). CS on D4. D3 scope trigger armed |
| B | 41-50 | A new STEVAL-MKIGIBV2 adapter in the same breadboard rows. Resistors still in |
| – | 51-52 | Oscilloscope on VDD and ground (section 12.5). Recorded after series B and before series C |
| C | 53-62 | A second GND wire from the XIAO to the adapter |
| D | 63-72 | A new XIAO ESP32S3. Resistors and the second GND wire still in. The diagnostic firmware was flashed through the ROM bootloader on COM13. The application ports were COM14 (data) and COM15 (shell) |
| E | 73-82 | Completely rebuilt on a new breadboard with new short jumpers. No resistors. All scope probes removed. CS on D3 (GPIO4) as in the [wiring table](../hardware/verdrahtung.md). INT1 open |
| F | 83-92 | As E, with another USB cable on another PC port (root hub port 5, no external hub) |
| – | 93-95 | Old firmware `568cb3b` (section 12.7) |

Times to the fault, in ms, in run order:

| Series | Runs | Fault after (ms) | Median | Mean | Zero-write | Intact |
| --- | --- | --- | --- | --- | --- | --- |
| Reference 2026-12-04 | 12 runs | Section 10.3 | 117 | 136 | – | – |
| A | 31-40 | 111.1, 218.1, 273.8, 181.4, 191.0, 55.3, 233.0, 124.3, 215.2, 73.6 | 186 | 168 | 3 | 7 |
| B | 41-50 | 158.0, 148.2, 808.3, 27.2, 97.7, 88.6, 21.0, 40.5, 339.5, 175.5 | 123 | 190 | 5 | 5 |
| C | 53-62 | 1201.3, 187.3, 289.6, 45.5, 149.1, 34.5, 14.8, 805.5, 249.6, 103.6 | 168 | 308 | 9 | 1 |
| D | 63-72 | 465.3, 204.0, 337.6, 31.4, 228.0, 105.5, 150.4, 67.6, 79.7, 161.6 | 156 | 183 | 8 | 2 |
| E | 73-82 | 1426.2, 119.7, 21.4, 104.0, 83.2, 1507.7, 213.5, 55.4, 227.5, 399.2 | 167 | 416 | 8 | 2 |
| F | 83-92 | 241.7, 200.8, 213.9, 514.6, 262.9, 97.9, 835.4, 379.1, 103.9, 110.9 | 228 | 296 | 10 | 0 |
| All of A-F | 60 runs | | 169 | 260 | 43 | 17 |

Every run failed. The medians of the six series lie between 123 and 228 ms. The spread within each series, 15 to 1508 ms, is far larger than the differences between the medians. No change in this list stopped the fault or clearly lengthened the time to it. No statistical test was run on these series.

### 12.3 Series A: series resistors (runs 31-40)

- Zero-write: runs 31, 35 and 36. In run 31 every byte from the fault offset is `0xFF`. In run 36 every byte is `0x00`.
- Intact: the other 7 runs.
- Several intact runs show a clean **1-bit left shift** of the whole byte stream from the fault entry on, while the FIFO keeps advancing.

Example, run 40, `sensor burst bad`, first bad entry 5:

| Field | Expected | Received |
| --- | --- | --- |
| Tag | `0x12` | `0x24` |
| Tag | `0x14` | `0x29` |
| Tag | `0x17` | `0x2F` |
| Y high byte | `0x39` | `0x72` / `0x73` |
| Z high byte | about `0x10` | `0x20` / `0x22` |

Each received byte is the expected byte shifted left by one bit, with the first bit of the next byte shifted in.

**Hypothesis, not proven:** the sensor counted one extra SCK edge and from then on shifted its data out one bit early. The slower edges with the resistors may have changed how the same disturbance shows, not whether it occurs. Against this: series C and D still had the resistors and were mostly zero-write (9 and 8 of 10).

This is a different picture from run 20 (section 10.6). There the sensor restarted a read frame at 00h with a 4-bit offset. Here the FIFO read continues, only shifted.

### 12.4 Series B: new adapter (runs 41-50)

The new STEVAL-MKIGIBV2 sat in the same breadboard rows as the old one. The resistors were still in.

- Zero-write: 5 runs.
- Intact: 5 runs. Four of them had shifted tags `0x2E`, `0x22`, `0x28` and `0x23`. These are the valid tags `0x17`, `0x11`, `0x14` and `0x11` shifted left by one bit, with the next bit shifted in.

The adapter is ruled out as the sole cause.

### 12.5 Oscilloscope: VDD and ground (runs 51 and 52)

**Setup.** R&S RTB2004 with RT-ZP03 10:1 probes, 15 cm ground leads clipped to `JP2/13`, the D3 trigger on CH4 (section 11.1).

| Run | Probe | Observed | Fault |
| --- | --- | --- | --- |
| 51 | CH3 on VDD at `JP1/1`, AC, 100 mV/div | Between bursts about ±40 mV, with a sawtooth of about 100 mV peak-to-peak and a period of about 2 µs (about 500 kHz). The same sawtooth is on the CS high level. During bursts a band of about +300 / −350 mV at the SCK rate. At 20 µs/div, no single larger event at the fault position | 220.5 ms, intact, byte offset 336 |
| 52 | CH2: tip **and** ground both at `JP2/13`, DC, 100 mV/div | About ±300 mV during bursts, with spikes to −450 mV | 615.5 ms, intact, byte offset 273 |
| 52 | CH3: tip at XIAO GND, ground at `JP2/13`, AC, 100 mV/div | About ±150 mV | (same run) |

**Reading.**

- CH2 in run 52 measures one point against itself. Its true value is zero, so its ±300 mV are pickup in the probe ground lead loop. This pickup dominates both ground measurements, and probably most of the ±330 mV band on VDD.
- No large real ground offset between the XIAO and the adapter is visible. Smaller offsets, below about 150 mV, are not excluded.
- The source of the 500 kHz sawtooth is not identified. It may be real ripple on the 3.3 V rail or pickup.
- A proper measurement needs the short ground spring at the probe tip, at the sensor pins.

### 12.6 Series C-F (runs 53-92)

- **C, second GND wire:** 9 of 10 zero-write. An extra ground path between the XIAO and the adapter does not stop the fault.
- **D, new XIAO:** 8 of 10 zero-write. The XIAO is ruled out as the sole cause.
- **E, rebuilt:** new breadboard, new short jumpers, no resistors, no scope probes, CS back on D3. 8 of 10 zero-write. This rules out the breadboard, the jumpers, the attached probes and pad D4 as the sole cause. Two runs lasted about 1.4 and 1.5 s, the longest of the day, but the median stayed at 167 ms.
- **F, other USB cable and port:** all 10 zero-write. The USB cable and the PC port are ruled out as the sole cause.

### 12.7 Old firmware `568cb3b` (runs 93-95)

**Method.** The 16:24 build of `568cb3b` from 2026-12-04 in the stage3 worktree, flashed unchanged with esptool. Captures with that worktree's `scripts/capture_xyz.py`. This firmware cannot reset the sensor, so each run is one 30 s capture after a power cycle. It has no register dump and no fault record, so the registers after the fault are not known. The setup is that of series F, with CS on D3 (GPIO4), which this firmware uses.

| Run | Change | Fault after | Tag error |
| --- | --- | --- | --- |
| 93 | Series F setup | 2944 samples, about 110 ms | `tag=0x00 slot=0 expected=2 entry=46` |
| 94 | Nearby devices switched off: oscilloscope, lamps, chargers, phone | 2240 samples, about 84 ms | `tag=0xFF` |
| 95 | INT1 connected (D1 → `JP2/14`) | 5888 samples, about 220 ms | `tag=0x25 slot=2`. `0x25` is `0x12` shifted left by one bit, the shifted type of section 12.3 |

`sample` on this firmware read x +81.7 mg, y −65.1 mg, z +1002.9 mg. The sensor lies flat, as before 2026-12-04. It is confirmed that the orientation is unchanged.

Result: the `568cb3b` build fails on today's hardware in the same way as the diagnostic firmware. The diagnostic additions are not the cause. Firmware older than `568cb3b`, such as `72c7738`, was not tested on today's hardware.

### 12.8 Verified history of 2026-12-04

Checked from the session logs of 2026-12-04. The four capture files were verified again on 2026-12-09 with `capture_xyz.py verify` from the stage3 worktree.

| File (`%LOCALAPPDATA%\Temp\`) | Clock | Mode | Samples | Duration | Watermark interrupts | Errors |
| --- | --- | --- | --- | --- | --- | --- |
| `m_5poll.xyz` | 5 MHz | `poll` | 803,712 | about 30.1 s | 15,913 | 0 |
| `m_10poll.xyz` | 10 MHz | `poll` | 803,392 | about 30.1 s | 12,266 | 0 |
| `m_10dma.xyz` | 10 MHz | `dma` | 803,200 | about 30.1 s | 12,999 | 0 |
| `m_5dma.xyz` | 5 MHz | `dma` | 802,944 | about 30.1 s | 17,568 | 0 |

- All four were recorded at 10:38-10:40 local time, with INT1 working.
- Further clean runs of about 60 s followed (about 1.6 M samples, `tag 0, dropped 0`), until about 14:35 local time (13:35 UTC).
- All of these predate the commit of `568cb3b` (16:20:47 +01:00). The four captures also predate the commit of `72c7738` (13:21). Which source each build contained is not recorded.
- After the power and the ribbon cable were unplugged later that day, every capture failed.
- The sensor board used in run 11 on 2026-12-04 was brand new.

### 12.9 What is proven, ruled out and still open

**Proven:**

- The sensor starts a new SPI frame at 00h in the middle of a burst while CS stays low at the adapter (section 10.7). As a write, the frame clears 00h-12h. As a read, it streams the register map.
- Some faults show a different picture: from the fault entry on, the received byte stream is the expected stream shifted left by one bit, and the FIFO keeps advancing (run 40 in section 12.3, section 12.4, run 95).
- On 2026-12-04, until about 14:35, the same bench and the same PC recorded clean captures at 5 and 10 MHz, in `poll` and `dma` mode, with INT1 working (section 12.8).
- The `568cb3b` build fails on today's hardware (section 12.7).

**Ruled out as the sole cause** (swapped or changed, the fault stayed):

| Suspect | Evidence |
| --- | --- |
| Sensor chip and sensor board | Run 11 (2026-12-04), a brand-new second board |
| Ribbon cable | Run 10 (2026-12-04), new cable |
| STEVAL-MKIGIBV2 adapter | Series B, runs 41-50 |
| XIAO ESP32S3 | Series D, runs 63-72 |
| Breadboard and all jumpers | Series E, runs 73-82 |
| An extra ground wire between the XIAO and the adapter | Series C, runs 53-62 |
| Edge rate on SCK, MOSI and CS | Series A-D, 100 Ω series resistors. The edge rate was not measured |
| Pad drive strength | Section 10.3 |
| SPI mode | Section 10.4: mode 3 fails too, only later |
| DMA against CPU transfer | Run 4, `nodma` |
| CS pad | D3 (series E and F) and D4 (runs 12-72) both fail |
| The sensor's I2C interface | Runs 14 and 15 |
| INT1 | Open in all diagnostic runs. Connected in run 95, which fails too. *Only the wire is ruled out, not the output in the sensor (section 16.5)* |
| CS jumper wire | Run 5 |
| Firmware from `568cb3b` on | Runs 93-95 |
| USB cable and PC port | Series F, runs 83-92 |
| Nearby devices | Run 94 |
| Attached scope probes | Series E and F without probes |
| Sensor orientation | `sample` in section 12.7 |

**Not swapped:**

- The PC. It supplies power and ground through USB.
- The mains outlet at the desk.

**Open:**

- **The root cause.** Nothing here proves it.
- **The PC and its supply and ground path.** By elimination this is the main remaining suspect. It is not proven. Against it: the same PC ran the clean captures of 2026-12-04, so a cause there would need a change on the PC or supply side since then.
- **Firmware older than `568cb3b`.** The clean captures came from older builds (section 12.8). `72c7738` and the builds of the morning of 2026-12-04 were not tested on today's hardware. The driver source is byte-identical between `72c7738` and `568cb3b` (section 2.1).
- **The signals at the sensor pins.** CS, SCK, VDD and GND have only been measured at the adapter, with 15 cm ground leads.
- **A small ground offset**, below about 150 mV (section 12.5).
- **The two fault pictures.** Why some faults restart the frame at 00h and others shift by one bit, and why the share of zero-write faults differs between the series (3 of 10 in A, 10 of 10 in F).

## 13. Remaining options

Superseded by [section 14.8](#148-remaining-options). Option 1 is done (section 14.2).

In this order:

1. **Isolate the PC.** Run the board without the PC. This needs a small addition to the diagnostic firmware: an autonomous self-test that starts the capture without a host, counts tag errors for, for example, 60 s, and keeps the result in RTC memory or NVS for readout after reconnecting. Power the board from a USB power bank or a phone charger. A clean result implicates the PC and its supply path.
2. **Another PC or a separate supply path.** Use another PC, for example a colleague's desktop, or a powered USB hub with its own supply, or a USB isolator between the PC and the XIAO.
3. **Probe at the sensor pins.** Use the short ground spring at the probe tip, or a logic analyser at 100 MS/s or more, to see SCK and CS as the sensor sees them.
4. **Ask ST support.** Send this evidence and ask whether the frame restart is known.
5. **Fallback if no root cause is found.**
   - A soldered prototype on perfboard or a PCB, with local decoupling at the sensor.
   - For production only: a documented recovery. Discard the bad block, mark the gap in the stream, re-apply the configuration and count the event. This is not acceptable at the current rate of one fault about every 150 ms.

Still open from section 11 and not in this list: the A/B test with `72c7738` (step 2), bypassing the adapter (step 4), CS at the sensor side of R3 (step 5) and the 2.5 MHz rate test (step 8).

## 14. Board results 2026-12-09 afternoon: runs 96-120

### 14.1 Setup

- The XIAO from series D on the rebuilt breadboard of series E, with the USB cable and port of series F. CS on D3 (GPIO4), INT1 on D1 to `JP2/14`, no series resistors, no scope probes. 3V3 to `JP1/1` and `JP1/2`, GND to `JP2/13`.
- 5 MHz, SPI mode 0, `dma`, drive 2.
- The application ports were COM14 (data, `MI_00`) and COM15 (shell, `MI_02`). Full captures used `capture_xyz.py record COM14 <file> --seconds 30`. Monitoring captures added `--profile monitoring`.
- Each run started with `sensor reset`, unless noted. Samples and errors come from `status` after the run, or from the error line of the recorder. At 26.667 kHz, 26,667 samples are 1 s.

### 14.2 Self-test without host traffic (runs 96-100)

The self-test of section 4.3 was armed with `sensor selftest 5 30`, and the board was rebooted. It stayed on the same PC and USB port, but no program opened its ports.

| Runs | Profile | Result |
| --- | --- | --- |
| 96-100 | monitoring, 30 s each | 802,880 samples each, 0 tag errors, all five sessions clean |

That is about 4 M samples without a fault. On the same bench, every host capture of series A-F failed within about 0.5 s. The PC as a supply and ground path is therefore unlikely to be the cause on its own.

### 14.3 Full against monitoring (runs 101-108)

The two profiles alternated on the same bench, from the same PC.

| Run | Profile | Variant | Samples | Result |
| --- | --- | --- | --- | --- |
| 101 | full | IDF Python 3.11 | 5,632 | tag error, about 0.21 s |
| 102 | monitoring | IDF Python 3.11 | 831,936 | clean, about 31 s |
| 103 | full | IDF Python 3.11 | 9,728 | tag error, about 0.36 s |
| 104 | monitoring | IDF Python 3.11 | 831,872 | clean, about 31 s |
| 105 | full | project `.venv`, Python 3.13 | 3,328 | tag error |
| 106 | full | project `.venv`, Python 3.13 | 1,280 | tag error |
| 107 | full | `spectrum 0` | 22,848 | tag error, about 0.86 s |
| 108 | full | `spectrum 0` | 1,792 | tag error |

- Both Python environments use pyserial 3.5.
- The fault entry of the later runs was mostly entry 4 of the 64-entry burst. Not every entry was recorded.
- The full profile streams the raw data at about 160 kB/s over the data port. The monitoring profile sends one statistics frame per second and no raw data outside events.

### 14.4 Older firmware `ea77a45` (run 109)

`ea77a45` (14:27 local time on 2026-12-04) is the last commit before the end of the clean captures of section 12.8. It predates the impact rhythm (`7d427a4`) and the monitoring profile (`568cb3b`). It was built in a temporary detached worktree and flashed with `esptool write-flash @flash_args`. The capture used the `capture_xyz.py` of that commit.

| Run | Firmware | Profile | Samples | Result |
| --- | --- | --- | --- | --- |
| 109 | `ea77a45` | full, the only profile in this build | 12,160 | tag error, about 0.46 s, `tag=0x01 slot=0 expected=1 entry=5` |

A firmware regression after `ea77a45` is therefore unlikely to be the cause. Builds older than `ea77a45` were not tested.

### 14.5 USB load on the shell port (runs 110-113)

A scratch script (not in the repository) sent `help` to the shell port in a loop and read every reply. This loads the USB link with about **152 kB/s** without the raw data path. A monitoring capture ran on the data port at the same time.

| Run | Shell load | Samples | Result |
| --- | --- | --- | --- |
| 110 | 152 kB/s | not read | tag error, `tag=0x00 slot=0 expected=0 entry=4` |
| 111 | 152 kB/s | not read | tag error, `tag=0x00 slot=0 expected=0 entry=4` |
| 112 | 152 kB/s | not read | tag error, `tag=0x00 slot=0 expected=0 entry=4` |
| 113 | none | 564,928 | clean, about 21 s |

- Two control runs before run 113 printed no error line, but their sample count was not read. They are not counted.
- An earlier batch is excluded. A load process from the first attempt still held COM15, so `sensor reset` could not run, and every capture of that batch stopped at the start check with `SPI clock check error=0x108 mismatches=768`. One run of the first attempt, with load, failed at entry 4 as runs 110-112 did.

**Result:** USB traffic alone triggers the fault, with or without the raw data path. Without the extra traffic, the same monitoring capture runs clean.

### 14.6 100 nF film capacitor at the adapter (runs 114-120)

A WIMA MKS 4 0.1 µF film capacitor was plugged across `JP1/1` (VDD) and `JP2/13` (GND) at the adapter, with short leads. It was still in place at the end of the session.

| Run | Shell load | Samples | Result |
| --- | --- | --- | --- |
| 114 | 152 kB/s | 64 | tag error, `tag=0xFF slot=3 expected=0 entry=4` |
| 115 | 152 kB/s | 37,696 | tag error, `tag=0x00 slot=0 expected=0 entry=4` |
| 116 | 152 kB/s | 17,280 | tag error, `tag=0xFF slot=3 expected=0 entry=4` |
| 117 | none | 80,064 | tag error, about 3.00 s, entry 4 |
| 118 | none | 106,752 | tag error, about 4.00 s |
| 119 | none | 564,096 | clean, about 21 s |
| 120 | none | 106,688 | tag error, about 4.00 s |

- The capacitor does not stop the fault under load.
- Without extra load, 3 of 4 runs failed. Before the capacitor, 3 of 3 controls were clean (runs 102, 104 and 113). Whether the capacitor made this worse or the difference is chance is open.
- Runs 117, 118 and 120 failed at almost exactly 3.00 s and 4.00 s. The monitoring profile sends its statistics frame once per second, so these faults may coincide with that USB traffic. This is not proven.

### 14.7 What is proven, ruled out and still open

**Proven** on this bench on 2026-12-09:

- With no host traffic, the capture runs clean for 5 × 30 s (section 14.2).
- With low host traffic (monitoring profile), it ran clean for 21-31 s in 3 of 3 runs before the capacitor (sections 14.3 and 14.5).
- With about 150-160 kB/s of USB traffic, on the data port (full profile) or on the shell port (`help` replies), it failed within about 1.5 s in every run, 14 of 14.
- Under load, the fault is mostly at entry 4 of the burst, about 45 µs after the start of a 448-byte burst at 5 MHz.

**Ruled out as the sole cause**, in addition to section 12.9:

| Suspect | Evidence |
| --- | --- |
| The PC as a supply and ground path on its own | Runs 96-100 on the same PC and port |
| Firmware after `ea77a45` | Run 109 |
| The raw data path (frame building, ring, data port) | Runs 110-112, monitoring capture with shell traffic |
| Spectrum computation | Runs 107 and 108 |
| The Python version on the host | Runs 105 and 106 |
| Supply noise at the sensor that 100 nF can filter | Runs 114-116 |

**Open:**

- **The mechanism.** It may be electrical coupling of USB activity into SCK, MOSI, CS or the supply. It may also be an interaction inside the ESP32-S3, for example between the USB peripheral, its interrupts and the SPI DMA. Nothing here tells them apart.
- **Why the bench ran clean until 14:35 local time on 2026-12-04.** The first fault in the session logs is at 17:13 local time. The PC installed the Windows 11 26H2 feature update at the reboot at 00:52 on 2026-12-05, after the first faults. Two other updates (KB5127694 and KB5121794) carry the date 2026-12-04, without a time. A change on the host side is possible but not shown.
- **Why both XIAOs behave the same.** A hardware fault in one board is unlikely.

### 14.8 Remaining options

Option 1 was tested in [section 15](#15-usb-gate-test-2026-12-09-evening-runs-121-138). It does not stop the fault.

In this order:

1. **Firmware test: no USB traffic during a burst.** Hold the data and shell output while the SPI DMA runs, and send only between bursts. If the fault disappears under the same load, this proves the coupling and fixes it at the same time. It changes the time-critical path, so it belongs on the diagnostic branch first.
2. **Scope at the fault position under load.** Trigger on the D3 output (section 4.2, CS on D4). Look at SCK and CS around entry 4 of the bad burst, with the short ground spring at the probe tip. A glitch on SCK there would point to an electrical cause.
3. **Search for known issues.** ESP32-S3 errata, ESP-IDF and TinyUSB issues about USB activity and SPI DMA.
4. **A powered USB hub or a USB isolator** between the PC and the XIAO, to separate the USB ground and supply from the PC.
5. **Fallback.** The monitoring profile with low USB traffic ran clean. A deployment over Wi-Fi or CAN would carry little USB traffic. The raw live view needs a fix from option 1 or 2.

## 15. USB gate test 2026-12-09 evening: runs 121-138

### 15.1 Idea and implementation

Option 1 of section 14.8: if the fault comes from USB transfers that run during an SPI burst, keeping them apart should stop it. Two facts from the stack make an overlap likely without a gate:

- TinyUSB runs the DWC2 controller in DMA mode (`CFG_TUD_DWC2_DMA_ENABLE 1` in `tusb_config.h` of esp_tinyusb 3.0.1), and `sdkconfig.defaults` sets `CONFIG_TINYUSB_CDC_EP_BUFSIZE=4096`. One flush can start a transfer of up to 4 KB, which lasts several 2.4 ms burst periods.
- The TinyUSB task runs on core 1 at priority 5, next to the capture task (priority 8).

The diagnostic gate (`spi usbgate on|off [<window us> <bytes>]`, default 600 µs and 512 bytes) works like this:

- The capture task marks each SPI access in `acquire()` with `usb_cdc::spi_begin()` and `usb_cdc::spi_end()`, and each FIFO burst start with `usb_cdc::note_burst()`.
- With the gate on, both CDC ports start an IN transfer only in a window right after an SPI access ends, only when their TX FIFO is empty and their IN endpoint idle, and with at most the set number of bytes. A writer that meets an SPI access waits for its end on an event group, for at most 3 ms.
- `note_burst()` counts the bursts, and the bursts that start while a writer is active, a TX FIFO holds data or an IN endpoint is busy. `spi` shows the counters, with the gate on or off.
- Host-to-device (OUT) traffic, the host's polling and SOF packets are not gated.

The gate code is on its own branch `diag/usb-gate` (`c21691f`), based on `ebdeb2d`. It is not on `diag/spi-fifo-debugging`, because it changes the fault rate even when it is off (section 15.5).

### 15.2 Setup

Bench as in section 14.1. The 100 nF capacitor of section 14.6 was still plugged in for runs 121-132 and removed before run 133. The shell load script was changed to keep at most two `help` commands in flight, so no backlog of replies is left after a run. Its throughput is therefore higher than in section 14.5. Two earlier batches of this session are excluded, because a backlog of `help` replies swallowed `sensor reset` and the counters. Every valid gate run below starts with `sensor reset`.

### 15.3 Results with the gate firmware

| Run | Gate | Profile and load | Samples to fault | Bursts started with USB busy | Shell throughput |
| --- | --- | --- | --- | --- | --- |
| 121 | off | monitoring, shell load | 3,392 | 42 of 54 | 825 kB/s |
| 122 | off | monitoring, shell load | 4,096 | 52 of 65 | 830 kB/s |
| 123 | on, 600 µs, 512 B | monitoring, shell load | 640 | **0** of 11 | 125 kB/s |
| 124 | on, 600 µs, 512 B | monitoring, shell load | 768 | **0** of 13 | 125 kB/s |
| 125 | on, 600 µs, 512 B | monitoring, shell load | 448 | **0** of 8 | 125 kB/s |
| 126 | on, 200 µs, 128 B | monitoring, shell load | 1,600 | **0** of 26 | 26 kB/s |
| 127 | on, 200 µs, 128 B | monitoring, shell load | 1,920 | **0** of 31 | 26 kB/s |
| 128 | on, 600 µs, 512 B | monitoring, no load | 1,024 | 0 of 17 | - |
| 129 | off | monitoring, no load | 128 | 0 of 3 | - |
| 130 | on, 600 µs, 512 B | full, no load | 704 | 0 of 12 | - |
| 131 | on, 600 µs, 512 B | full, no load | 4,032 | 7 of 64 | - |
| 132 | off | full, no load | 6,016 | 40 of 95 | - |
| 133 | off, capacitor removed | monitoring, no load | 3,840 | 0 of 61 | - |
| 134 | off, capacitor removed | monitoring, no load | 23,360 | 0 of 366 | - |
| 135 | off, capacitor removed | monitoring, no load | 13,824 | 0 of 217 | - |

Every run failed with a tag error, mostly at entry 4.

### 15.4 Reference: `ebdeb2d` without the gate code (runs 136-138)

`ebdeb2d` was flashed from the pre-push build, without the gate code. Same bench, capacitor removed.

| Run | Profile and load | Samples | Result | Core 1 at 10 s |
| --- | --- | --- | --- | --- |
| 136 | monitoring, no load | 564,544 | clean, about 21 s | 13.2 % busy, SPI 3.1 % (74 µs per block) |
| 137 | monitoring, no load | 301,696 | tag error at entry 4, about 11 s | 13.2 % busy |
| 138 | monitoring, no load | 564,608 | clean, about 21 s | 13.2 % busy |

### 15.5 What the gate test shows

- **The gate works as designed.** With it on, no burst started during a USB IN transfer (0 of 106 in runs 123-128, 7 of 64 in the full run 131). Without it, 65-80 % of the bursts under load started during one.
- **It does not stop the fault.** With the gate on, every run failed, and faster than without it.
- **The overlap of USB IN transfers with a burst is therefore not the mechanism**, or not the only one. Still running during a burst are the host's polling and OUT packets, SOF packets, the USB interrupt, the TinyUSB task on core 1, and the shell and data tasks on core 0.
- **The gate firmware fails much more often than `ebdeb2d`, even with the gate off** (runs 129 and 133-135 against 136-138, same bench and profile). With the gate off, the only added work in the hot path is two atomic flags per SPI access and `note_burst()` before each burst: two `tud_cdc_n_write_available()` and two `usbd_edpt_busy()` calls on core 1. The fault is therefore sensitive to small changes in what the firmware does around a burst. This is a new clue. It is not explained.
- **The no-load baseline varies.** Monitoring without load ran 3 of 3 clean before the capacitor (section 14), 2 of 3 on `ebdeb2d` now. A single clean run is weak evidence.

### 15.6 Costs of the gate, measured and forecast

| Resource | Effect | Basis |
| --- | --- | --- |
| Static RAM | +236 bytes DIRAM | `idf.py size`, gate build against `ebdeb2d` |
| Heap | about 40 bytes for one event group | forecast, not measured |
| Flash | +3.9 KB image | `idf.py size` |
| USB throughput, shell port | 825 kB/s off, 125 kB/s at 600 µs / 512 B, 26 kB/s at 200 µs / 128 B | runs 121-127 |
| USB throughput, raw stream | needs about 160 kB/s. 512 B per 2.4 ms period caps a port at about 210 kB/s in theory, but the shell port reached only 125 kB/s, so the raw stream would fall behind | forecast from runs 123-125 |
| Latency | up to one burst period (2.4 ms) plus the wait for the window, on every port | forecast |
| Core 1 | two event group calls per SPI access, a few µs per 2.4 ms, under 0.5 % | forecast. Core 1 load could not be read under the gate, because every run failed before the mid-run `status` |
| Core 0 | writers block for up to 3 ms instead of polling. No measurable change expected | forecast |

**Production:** a sensor node that sends statistics and events over Wi-Fi or CAN carries little USB traffic, so the gate would neither help nor cost much there. The gate covers only USB. Since it does not stop the fault, it should not go into the regular firmware. It stays a diagnostic tool on its own branch, because it changes the fault rate even when it is off.

### 15.7 Next options

Superseded by [section 16](#16-quiet-bursts-spi-clock-and-int1-runs-139-172-2026-12-09-evening): option 1 was tested there and the INT1 output was found as the trigger.

In this order:

1. **Quiet bursts.** Keep both cores as idle as possible during a burst: no processing on core 1 while the DMA runs, the TinyUSB task moved to core 0 or suspended, and no USB work on core 0. If the fault disappears, the trigger is chip activity during the burst, electrical or internal. If not, look outside the chip.
2. **Timing around the burst start.** The fault sits at entry 4, about 45 µs after the burst starts, and reacts to a few µs of extra work before the burst. Measure the CS high time between the status read and the burst, and add a deliberate delay before the burst. The datasheet gives CS setup (5 ns) and hold (20 ns) times but no minimum CS high time ([IIS3DWB datasheet, page 8](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=8)).
3. **Scope or logic analyser at the fault** (section 14.8, option 2), with the D3 trigger and short ground springs.
4. **Search known issues** (section 14.8, option 3).

## 16. Quiet bursts, SPI clock and INT1: runs 139-172 (2026-12-09, evening)

### 16.1 Summary

**With the INT1 output of the IIS3DWB switched off (`INT1_CTRL` = `0x00`) and the FIFO read on a 4 ms timer, every run was clean**: 4 of 4 monitoring runs under full shell load and 3 of 3 full raw captures. With INT1 on, every alternating run failed within 0.25 s. Keeping the chip quiet during the bursts did not help. The fault position follows the point in the burst where the FIFO level falls below the watermark. This confirms the hypothesis in [USB raw data fault: INT1 hypothesis](usb-rohdaten-int1-hypothese.md). The acceptance capture is in section 16.6.

### 16.2 Reference: `ebdeb2d` (runs 139-143)

| Run | Profile and load | Samples | Result |
| --- | --- | --- | --- |
| 139 | monitoring, no load | 213,440 | tag error, entry 4 |
| 140 | monitoring, no load | 267,520 | tag error, entry 5 |
| 141 | monitoring, no load | 564,672 | clean, about 21 s |
| 142 | monitoring, shell load about 780 kB/s | 4,032 | tag error, entry 4 |
| 143 | monitoring, shell load about 780 kB/s | 1,728 | tag error, entry 5 |

Together with runs 136-138, `ebdeb2d` without load ran 3 of 6 times clean.

### 16.3 Quiet bursts (runs 144-154)

Branch `diag/quiet-burst` adds `spi quiet 0..7`, a bit mask that applies to each FIFO burst:

- **1** processes the previous block after the burst instead of during the DMA, so core 1 only waits while the burst runs.
- **2** suspends the TinyUSB task (core 1, priority 5) for the burst.
- **4** wakes a task on core 0 at priority 20 that spins until the burst ends, so the data stream and shell tasks cannot run. Interrupts still run.

`spi` shows the bursts run in quiet mode, how often core 0 was not held in time, and the longest hold.

| Run | Mode | Load | Samples | Result | Hold |
| --- | --- | --- | --- | --- | --- |
| 144 | 0 | shell | 7,680 | tag error, entry 4 | - |
| 145 | 7 | shell | 1,280 | tag error, entry 7 | 21 bursts, 804 µs, never late |
| 146 | 0 | shell | 1,600 | tag error, entry 4 | - |
| 147 | 7 | shell | 512 | tag error, entry 7 | 9 bursts, 808 µs |
| 148 | 7 | shell | 3,968 | tag error, entry 6 | 63 bursts, 804 µs |
| 149 | 0 | none | 564,928 | clean, about 21 s | - |
| 150 | 7 | none | 4,480 | tag error, entry 4 | 71 bursts, 805 µs |
| 151 | 0 | none | 106,752 | tag error, entry 4 | - |
| 152 | 7 | none | 256 | tag error, entry 4 | 5 bursts, 807 µs |
| 153 | 0 | none | 564,480 | clean, about 21 s | - |
| 154 | 7 | none | 2,304 | tag error, entry 4 | 37 bursts, 811 µs |

Quiet mode 7 does not stop the fault. Without load it makes the fault much more frequent (3 of 3 within 0.2 s, against 1 of 3 in mode 0), as the USB gate did (section 15). Chip activity during the burst is therefore not what triggers it. Quiet mode 7 changes when the burst starts after the watermark interrupt, and with it the FIFO level at the start (section 16.5).

### 16.4 SPI clock (runs 155-160)

Mode 0, monitoring, shell load, set with `spi clock`.

| Runs | Clock | Fault entries |
| --- | --- | --- |
| 155-157 | 2.5 MHz | 9, 7, 8 |
| 158-160 | 10 MHz | 4, 4, 4 |
| earlier runs | 5 MHz | mostly 4, sometimes 5 |

The fault is neither at a fixed time nor at a fixed byte after the burst start. It fits the point where the FIFO level falls below the watermark. While a burst reads, the sensor adds one entry every 37.5 µs. Each entry read lowers the level by 1 − t<sub>entry</sub> / 37.5 µs: about 0.40 entries at 2.5 MHz, 0.70 at 5 MHz and 0.85 at 10 MHz. From the same start level, the crossing at entry 4 at 5 MHz moves to about entry 7 at 2.5 MHz (4 × 0.70 / 0.40) and to about entry 3-4 at 10 MHz (4 × 0.70 / 0.85). The model comes from the [INT1 hypothesis](usb-rohdaten-int1-hypothese.md) and the [FIFO description in AN5444, section 6](../referenz/pdf/ST_AN5444_IIS3DWB.pdf#page=22).

### 16.5 INT1 on against INT1 off (runs 161-171)

The same branch adds two diagnostic settings, both applied with a sensor reset and checked by the register dump and check:

- `sensor int1 on|off` writes `INT1_CTRL` (0Dh) = `0x08` (watermark on INT1, default) or `0x00` (INT1 output off). With INT1 off no watermark interrupt arrives, and the capture task reads the FIFO on its existing 4 ms wait timeout. Each wake reads as many 64-entry bursts as the FIFO holds.
- `sensor wtm <n>` sets the watermark WTM[8:0] in `FIFO_CTRL1` (07h) and `FIFO_CTRL2` (08h). It was left at 64 in all runs here.

With INT1 off, the sensor's internal watermark flag (`FIFO_WTM_IA` in `FIFO_STATUS2`) still changes at 64. Only the INT1 output stays still.

| Run | INT1 | Profile and load | Samples | Result | FIFO level before the bad burst |
| --- | --- | --- | --- | --- | --- |
| 161 | on | monitoring, shell load | 6,016 | tag error, entry 4 | 64 |
| 162 | off | monitoring, shell load | 565,120 | **clean**, 21 s | - |
| 163 | on | monitoring, shell load | 1,728 | tag error, entry 5 | 65 |
| 164 | off | monitoring, shell load | 564,928 | **clean**, 21 s | - |
| 165 | on | monitoring, shell load | 1,216 | tag error, entry 4 | 64 |
| 166 | off | monitoring, shell load | 564,928 | **clean**, 21 s | - |
| 167 | off | monitoring, shell load | 564,288 | **clean**, 21 s | - |
| 168 | off | full, no extra load | 805,184 | **clean**, 30.09 s | - |
| 169 | on | full, no extra load | 1,088 | tag error, entry 4 | 64 |
| 170 | off | full, no extra load | 805,888 | **clean**, 30.11 s | - |
| 171 | off | full, no extra load | 270,976 | **clean**, 10.1 s | - |

- The shell load ran at 796-902 kB/s in runs 161-167.
- `capture_xyz.py record` rejects the INT1-off files with `No INT1 watermark interrupts received`, its check for a working INT1 wire. A scratch wrapper ran `capture_xyz.verify` with only that check relaxed. Runs 162, 168, 170 and 171 pass every other check: continuous samples, frame sequence, final STATUS with no FIFO, SPI, tag or dropped-block errors, 30 statistics windows and 30 spectra per 30 s. Run 169 fails with the tag error.
- With INT1 off, the host's rate estimate reads 26,761 Hz against 26,627 Hz from the frequency trim. Clean INT1-on captures from the same day read 26,758-26,763 Hz as well, so the difference comes from the sensor, not from the timed reads.

**What this shows:** the fault needs the INT1 output. The internal watermark flag alone, at the same threshold, does not cause it. The fault sits where the level drops below the watermark during a burst, which is when the INT1 output falls. INT1 was open at the XIAO in the diagnostic runs before run 95 (section 12.9) and the fault occurred there too, so the external wire is not required. Whether the output driver disturbs the SPI input inside the sensor electrically, or the INT1 logic interferes with the SPI interface, is open. The hypothesis page cites an [ST community thread](https://community.st.com/mems-sensors-48/errata-sheet-for-iis3dwb-3139) that reports stable operation after turning the INT1 output off. The thread was not checked here, and no ST errata sheet covers it as far as known.

It also explains the earlier findings. USB load, the USB gate and the quiet modes change the time from the INT1 rising edge to the start of the burst, and with it the FIFO level at the start and the moment in the burst at which INT1 falls. The reason why the bench ran clean until 2026-12-04, 14:35 local time, is still open.

### 16.6 Long captures (runs 172 and 173)

**Run 172, diagnostic build.**

Full profile, INT1 off, planned for 3600 s, shell port open but idle. **Stopped on purpose after about 13 minutes** to run the acceptance on the fix firmware instead: `status` showed 20,861,696 samples, errors fifo 0, spi 0, tag 0, dropped 0, ring peak 16 of 128 blocks, core 1 22.2 % busy. The `.partial` file has no final STATUS because the recorder was stopped.

**Run 173, acceptance on the fix firmware.** Branch `fix/int1-timed-fifo`, based on the stage 3 impact rhythm branch (`568cb3b`): `INT1_CTRL` = `0x00`, no GPIO interrupt, FIFO read after a 4 ms wait. Full profile, 3600 s, `status` on the shell port every 10 s. `capture_xyz.py verify` passed without any relaxed check:

| Item | Value |
| --- | --- |
| Samples | 96,335,808 in 3600.18 s, no gap |
| Errors | FIFO 0, SPI 0, tag 0, dropped 0 (also in all 313 `status` polls) |
| Ring peak | 17 of 128 blocks |
| FIFO wake-ups | 489,339: 136 per second, 3.1 blocks per wake |
| Windows and spectra | 3612 each |
| Core 1 | 22-23 % busy, SPI 3.0 % (72 µs per block) |

The wake period is 7.4 ms on average, not 4 ms: the task reads and processes every complete block before it waits again. Section 16.7 is corrected accordingly.

### 16.7 Costs and forecast of INT1 off with timed reads

| Item | Effect | Basis |
| --- | --- | --- |
| RAM and flash | none for the fix itself. The diagnostic switches add a few bytes | build |
| Core 1, full profile | 21.3 % and 22.3 % busy, SPI 2.7 % and 2.6 % (63-64 µs per block) | runs 168 and 170, `status` at 15 s |
| Core 1, monitoring, INT1 on | 13.2-13.7 % busy, SPI 3.1 % (73-74 µs per block) | runs 136-141 and 149-153 |
| SPI time per block | about 10 µs less, because a wake drains several blocks with fewer status reads | as above |
| Latency | the oldest sample waits about 7.4 ms on average in the sensor FIFO instead of about 2.4 ms (forecast was 4-5 ms) | run 173 |
| FIFO headroom | 512 entries are about 19 ms. A wake finds about 197 entries on average, so about 12 ms are left, against about 17 ms with the watermark interrupt | run 173 |
| Capture ring | high water 14-15 of 128 blocks in the full profile | runs 168 and 170 |
| Wake-ups | 136 timer wakes per second with 3.1 blocks each, instead of about 417 watermark interrupts (forecast was about 250) | run 173 |

*Corrected on 2026-12-22: 7.4 ms and 197 entries belong to a whole cycle from wake to wake. When the wait ends, about 165 entries are waiting and the oldest is about 6 ms old, so about 13 ms are left ([model](../firmware/datenpfad-und-verarbeitung.md#22-one-block-step-by-step)).*

**Production:** the fault also occurs without heavy USB traffic (runs 137, 139, 140, 151). The fix therefore matters for every profile, including monitoring over Wi-Fi or CAN, not only for the raw USB stream. For the 1 s windows, the 10 s event pre-trigger and the 10 Hz GSVmulti stream, 2-3 ms of extra latency are negligible.

**The fix** is on branch `fix/int1-timed-fifo`: `INT1_CTRL` = `0x00` permanently, no GPIO interrupt, the FIFO read after a 4 ms wait, a recorder that checks FIFO wake-ups instead of INT1 interrupts, and wiring docs with INT1 optional. It passed run 173. The diagnostic switches stay on branch `diag/quiet-burst`.
