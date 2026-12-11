# Changelog

Notable firmware and documentation changes. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and version numbers follow [Semantic Versioning](https://semver.org/). Releases use Git tags of the form `vX.Y.Z`.

## [Unreleased]

### Added

- The data port output (`output usb|tcp`) is saved with the other settings, so a node set to TCP comes back on TCP after a restart.
- [Wi-Fi station and TCP setup](docs/wifi-tcp.md): provision a station through the USB shell and select a live binary stream on TCP port 5001.
- Field basics ([deployment profiles](docs/firmware/einsatzprofile.md)):
  - 8 MB flash with `partitions.csv`: two 3 MB OTA slots, 64 KB NVS, a factory NVS and a storage partition.
  - Shell command `range 2|4|8|16`: selectable sensor full scale. INFO, the resampler, the event raw data, GSVmulti and the Python tools follow the session's range.
  - Settings and the learned band are saved in NVS (`node_store`). After a restart a band learned with the same settings arms at once; the band header marks it with state bit 32, and `events.py` replays the rule.
  - Presets `machine`, `rail-carbody`, `rail-bogie` and `rail-axlebox` (`preset`), and `store`, `store forget` and `store stress`.
- Documentation: [optimisation catalogue](docs/firmware/optimierungen.md) with an effort/benefit chart, [modularity](docs/firmware/modularitaet.md) and [deployment profiles](docs/firmware/einsatzprofile.md).
- Documentation: [event detection](docs/firmware/ereigniserkennung.md) page for the band, thresholds, phases, events and the impact rhythm mode, with a band diagram from the new `scripts/generate_band_diagram.py`. The resource charts show the stage A and code-in-PSRAM measurements of 2026-12-11.
- [Detection research](docs/research/detection-improvements.md) with offline Python replays of vibration recordings, public bearing and railway datasets, and simulated faults on recorded backgrounds.
- Documentation: [improving fault detection](docs/firmware/fehlererkennung-verbessern.md) explains the detection research for beginners and records the project's assessment: a fixed health reference with EWMA (stage C) first, frequency-band channels in shadow mode after the learned set shrinks, heavier analysis on the gateway. The research report has a reading guide, and the deployment profiles list the preset ranges as an open point.
- Baseline v2, stage A ([design](docs/firmware/baseline-v2-design.md)): the band is learned from single window values instead of minute medians. Per channel it has a center (median), a spread (1.4826 × MAD of the window values) and a normal range between the quantiles `lo` and `hi` (default 1 % and 99 %). Learning modes `fixed` and `continuous` (default), a learning time of 30 s to 7 days and a horizon of 1 min to 24 h, set with `trigger mode`, `trigger learn`, `trigger horizon` and `trigger quantile` on the shell or `LEARN`, `MODE`, `HORIZON`, `K` and `RESET` on the data port. After every window the device sends a band group of ten STATUS frames (flags 4 and 8) with the thresholds and verdict bits that judged that window. `capture_xyz.py verify` checks the groups, and `events.py check` replays them through a v2 model and compares every window.
- Shell command `download`: restarts the board into the ROM download mode, so it can be flashed without pressing BOOT and RESET. Flash with esptool and `--after watchdog-reset` so the application starts afterwards.
- [SPI and FIFO diagnosis](docs/diagnostics/spi-fifo-debugging.md) of the tag fault from 2026-12-04, with board runs 1-173 and the [INT1 hypothesis](docs/diagnostics/usb-rohdaten-int1-hypothese.md) that led to the fix. The diagnostic firmware it describes stays on branch `diag/quiet-burst`.
- Full-rate IIS3DWB XYZ acquisition with a FIFO watermark interrupt, SPI DMA and a buffered USB CDC data stream.
- Windows recorder and offline verifier for the XYZ1 binary format, including sensor configuration and acquisition counters.
- A second USB CDC interface for the monitoring shell and a Windows test that exercises it during a raw recording.
- The raw data port starts a recording automatically when a program opens it.
- Shell greeting, prompt, command table, multi-line status and ANSI colours for terminal use.
- GSVmulti mode: the shell commands `mode raw|gsvmulti` and `stream on|off` switch the data port to a 10 Hz text stream for GSVmulti. A ready-made session file is in `docs/firmware/`.
- Beginner documentation: [setup](docs/setup.md), [quickstart](docs/quickstart.md), [USB interfaces](docs/usb-schnittstellen.md) with port overview, shell commands, XYZ1 and GSVmulti formats and log access, [configuration](docs/config.md), [live view](docs/live-view.md) and [troubleshooting with glossary](docs/glossar-fehlersuche.md). Diagrams use Mermaid.
- Offline live view `tools/xyz-live.html` for Chrome, Edge and Firefox. It reads frame format v1 over Web Serial and shows board tilt in 3D, spectrum, waterfall, three-axis signal and stream health. It can record `.xyz` files for `capture_xyz.py verify` and includes a labelled simulator.
- Draft [concept](docs/firmware/sensorknoten-konzept.md) for the smart sensor node: 10 kHz resampling, on-device statistics and spectra, median-based event detection and a GSV-32-style frame protocol to the CAN Edge gateway.
- Stage 1 of the sensor node: polyphase resampler from 26.667 kHz to exactly 10 kHz (405 taps, 80 dB) and per-axis statistics per 1 s window (mean, min, max, RMS, peak, kurtosis). Results go to STATS frames and the shell command `stats`. `scripts/window_stats.py` holds the filter design and a reference check for recordings.
- The shell command `status` shows free heap memory.
- Stage 2 of the sensor node: Welch amplitude spectrum per axis with esp-dsp (4096 points, 50 % overlap, periodic Hann, 2.44 Hz bins), averaged over an interval set with the new shell command `spectrum <s>` (default 1 s, 0 = off). `spectrum` shows the strongest frequency per axis. `window_stats.py check` compares every spectrum with a numpy reference.
- [Resources and optimisation](docs/firmware/ressourcen-und-optimierung.md) page with measured core 1 load, latency, static RAM and free heap, the Wi-Fi memory demand and the projected gains of the open optimisations. `scripts/generate_performance_charts.py` generates its charts.
- [Data path and processing](docs/firmware/datenpfad-und-verarbeitung.md) page: sensor FIFO and SPI burst, capture ring, buffer overview, polyphase resampler, window statistics, Welch spectrum and FFT, USB frame order and the role of PSRAM. `scripts/generate_signal_chain_diagrams.py` generates its three diagrams.
- Stage 3 of the sensor node (not yet verified on hardware): a median/MAD baseline over 24 h of minute medians for RMS, peak and kurtosis per axis, triggers per 1 s window and per 100 ms peak, and events with up to 10 s of pre-trigger raw data at 10 kHz from a 26 s PSRAM ring. New EVENT frame (`0xE6`) and RAW stream 1 for event data. New shell commands `events`, `baseline`, `baseline reset` and `trigger ...`. `scripts/events.py check` replays a recording through a reference model of the baseline and checks every event. The live view counts events and shows the active and the last one.
- Monitoring profile for the data port: statistics and events only, with 10 kHz raw data and pre-trigger sent only around an event, as the CAN Edge gateway will receive it. The spectra are not computed. The PC picks the profile per session with `MONITOR` or `FULL`, the shell sets the default with `mode monitor` or `mode raw`, and INFO version 2 announces it. `capture_xyz.py record --profile monitoring` records and verifies such sessions, and the live view offers a **Monitoring** / **Full rate** switch with a statistics table, an RMS trend with event marks and a matching simulator.
- Live trigger band (not yet verified on hardware): after every 1 s window, in both profiles, the data port sends a baseline STATUS frame (`0xE4` with flags 2) with the monitoring phase, learning progress, `k`, the floors and median and MAD of all nine channels. Older `capture_xyz.py` and live view versions ignore it. `capture_xyz.py verify` decodes and checks it and reports `baseline_frames`. The live view's vibration trend now shows RMS, peak or kurtosis in one lane per axis with the trigger threshold, end threshold and median of each channel, the learning progress, and a simulator that learns its own baseline.
- Drop triggers (not yet verified on hardware): a window value below `min(median − k × sigma, 0.5 × median)` starts an event with EVENT flag 64, for example when a machine stops. Only channels with a median at or above their floor can drop. On by default, `trigger drop on|off` on the shell. The baseline STATUS options byte announces it with bit 1, and `baseline` lists the drop thresholds. `events.py check` models it (`--no-drop` for devices with it off) and `capture_xyz.py verify` reports the drop thresholds.
- Live view detection stage: the monitoring view shows the detector state as Learning baseline → Armed → Event, one channel with every window as a dot against its learned two-sided band, the spread of the values, labelled thresholds and a plain explanation of the feature and the rule. The trends span 1 min, 10 min or 1 h and scroll smoothly between windows. The simulator has controls for its learning time, the margin `k` and machine faults (overload, growing bearing damage, stop, impact), and ends events like the firmware.
- [Baseline v2 design note](docs/firmware/baseline-v2-design.md) (proposal): adjustable learning time with fixed and continuous modes, a band from the spread of the window values, visible adoption of lasting changes, a health reference that never adapts, and the STATUS frames the live view needs.
- XYZ Live's simulator learns a stable load cycle from individual 1 s windows. The expected range and symmetric trigger margins follow the learned phase, and the model stays fixed after learning. A **Phase shift** control exercises detection with unchanged load amplitude. The page reads each window's thresholds and verdicts from its v2 STATUS group.
- `PRODUCT.md`, `DESIGN.md` and `.impeccable/` design context for the live view.
- Seeed XIAO ESP32S3 pinout and the manufacturer schematic.
- Complete sensor-to-XIAO wiring diagram and a Python generator for all three wiring SVGs.
- `.clang-format` for clang-format 20, with four-space indentation and function braces on a separate line.
- Forgejo Actions workflow to check formatting and run `idf.py build` in `espressif/idf:v6.0.2`.
- Local pre-push check (`.githooks/pre-push`, `scripts/check.ps1`, `scripts/setup.ps1`) that checks formatting and builds the pushed commits until a Forgejo runner exists.
- Interactive [firmware tour](docs/firmware-tour.md) `tools/firmware-tour.html`: a drawing of the bench with the source lines of each step pinned to the wires they drive, plus tasks, FIFO, ring, ports and sensor registers per step. `scripts/generate_firmware_tour.py` embeds the current sources, resolves code anchors to line numbers and checks the pins against the wiring table.

- FIFO bursts by DMA with interrupt and a double buffer: the capture task processes block n while block n+1 is read. Core 1 load drops from 57 % to 30 %. The shell command `status` shows the measured core 1 and SPI load, and `spi clock <MHz>` and `spi poll|dma` switch the SPI setup for the next capture. Every capture start checks the sensor registers at the chosen clock. A 1 h run at the default 5 MHz with DMA had no errors.
- The resampler computes its dot product with ESP-DSP (`dsps_dotprod_f32`) on 16-byte aligned, shifted copies of the taps. Together with `-O2` core 1 load drops from 29 % to 23 %. `stats` splits the processing time into resampler, statistics, spectrum and monitor, and `resampler plain|dsp` switches the dot product for the next capture.
- The [resources page](docs/firmware/ressourcen-und-optimierung.md) compares the forecast and measured effect of every optimisation, shows memory before and after PSRAM and the projected gains of the planned steps. The chart generator writes a sixth chart, `perf-forecast-vs-actual.svg`.

### Changed

- Documentation brought in line with the field basics: saved settings and band instead of "lost at reset", selectable range and gain, `download` for reflashing, the band group and five tasks in the data path, dated measurements, and navigation lines on every firmware page. The stage 3 baseline text on several pages now links to the event detection page instead of repeating it.
- The firmware executes from PSRAM (`CONFIG_SPIRAM_XIP_FROM_PSRAM`), so flash writes no longer stall the capture task. Core 1 load fell from 22.4 to 18.9 % in the full profile.
- **`trigger k` changed its meaning** with baseline v2: it is now a margin beyond the normal range (`hi` and `lo`) in spreads, 0.5 to 20, default 3, instead of a distance from the median in sigma (1 to 100, default 6). The trigger is `max(hi + k × spread, floor)`, the drop trigger `lo − k × spread`; the fixed ½ and ¾ caps of the drop thresholds are gone. The minimum of two learned minutes is replaced by 30 learned windows, and the v1 baseline STATUS (flags 2) by the band group. During an event the band and thresholds are held. `trigger learn` and `trigger mode` start learning anew.
- The live view shows the triggering axis and feature of each event with its value, baseline and threshold, plus its duration and pre-trigger time. The offline simulator includes an impact example with pre-trigger data, and the [live view page](docs/live-view.md) describes a trigger bench test.
- Readability comments in the capture and data stream code: `unpack()` is now `validate_and_unpack_fifo_block()`, and `RawStream::service()` is split into connection handling, auto start and frame sending.
- The [data path page](docs/firmware/datenpfad-und-verarbeitung.md) describes stage 3: the DMA burst with two buffers, buffers in PSRAM, the monitor with baseline, triggers and event raw data, the frame order with EVENT frames and the measured processing split.
- The data stream and the shell use a `transport::Port` interface instead of TinyUSB. `usb_cdc.cpp` holds the TinyUSB setup and the two CDC ports, `frame_builder.cpp` the frame payloads and `shell_commands.cpp` the shell commands without I/O. `usb_data` and `usb_shell` are now `data_stream` and `shell`, also as FreeRTOS task names. The behaviour on USB is unchanged. This prepares a TCP port for stage 4.
- `scripts/check.ps1` without arguments also checks the formatting of new, not yet tracked source files and skips deleted ones.
- `scripts/check.ps1` regenerates the `sdkconfig` of the pre-push worktree when `sdkconfig.defaults` changes. Before, a setting such as `CONFIG_SPIRAM` from a push of another branch survived and broke or falsified the build.
- **Breaking:** the data port sends frame format v1 instead of XYZ1. It follows the GSV-32 envelope (`0xAA`, type, length, CRC-16/MODBUS, `0x85`, big-endian) with a common header of configuration number, sequence, sample index and timestamp. Frame types are INFO, RAW, STATS, SPECTRUM, STATUS and ERROR. `capture_xyz.py`, `check_usb_shell.py`, the tests and the live view read the new format. Recordings in the old XYZ1 format can no longer be verified.
- The live view shows the statistics and spectra computed on the XIAO.
- The firmware builds with `-O2` (`CONFIG_COMPILER_OPTIMIZATION_PERF`) instead of `-Og`. Assertions stay enabled. Delete the local `sdkconfig` once.
- The CPU runs at 240 MHz (`sdkconfig.defaults`). Delete the local `sdkconfig` once so the setting takes effect.
- PSRAM is enabled (octal, 80 MHz) and holds the spectrum buffers, the baseline and the event ring. Delete the local `sdkconfig` once. The `status` memory line now shows internal RAM and free PSRAM.
- The shell greets 50 ms after the port opens. Before, Windows programs such as pyserial could discard the greeting. Backspace and DEL edit the input line. Arrow keys and other escape sequences are ignored.
- The shell sends plain text by default, so no terminal shows codes such as `␛[1m`. `color on` turns on ANSI colours for the current connection.
- Wiring documentation and diagrams now state that INT1 is needed for recording. It stays open only for the first `WHO_AM_I` test.
- Moved the shell and data format descriptions from the bring-up page to the USB interfaces page. The README has a reading path.
- Switched the wiring documentation from the ESP32-S3-DevKitC-1 to the XIAO ESP32S3.
- Translated the project documentation, diagram labels and code comments to English.

### Fixed

- Live view: the full-rate spectrum and signal draw as canvas paths instead of writing every pixel, which cuts a frame from about 13 ms to 3.5 ms at the same size. The 3D board and the plots no longer flash black or blank when the layout changes size, because they redraw before the browser paints.
- Corrupt FIFO tags a few entries into a burst: the IIS3DWB INT1 output, switching as the FIFO level fell below the watermark during the burst, disturbed the SPI read. The firmware now keeps INT1 off (`INT1_CTRL` = `0x00`) and reads the FIFO every 4 ms. INT1 no longer needs a wire. A wake comes every 7.4 ms on average instead of every 2.4 ms, so raw samples wait about 5 ms longer in the sensor FIFO. A 1-hour full-rate capture ran without errors. The STATUS frame keeps its format; its last counter now counts FIFO wake-ups, and the verifier reports `fifo_wakeups` instead of `watermark_interrupts`. XYZ Live and the firmware tour describe the timed reads.
- The firmware tour builds again: three code anchors had gone stale with the Stage 3 merge.
- Event raw data of a later event no longer gets lost at the end of a session. When the earlier event's raw data had been sent completely, the data stream sent the final STATUS before the next event's samples.

## Baseline – 2026-12-02

### Added

- ESP-IDF 6.0.2 project scaffold for the ESP32-S3 with a C++ entry point and native USB console.
- STEVAL-MKI208V1 and STEVAL-MKIGIBV2 wiring documentation, manufacturer references and checksums.
