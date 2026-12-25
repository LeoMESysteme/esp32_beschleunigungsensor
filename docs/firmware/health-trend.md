# D2 health reference and slow trend

[Stage C replay](../research/stage-c-prototype.md) · [Baseline v2](baseline-v2-design.md) · [D2 plan](../superpowers/plans/2026-12-16-xyz-setup-und-fehlererkennung.md#d2--schleichende-änderungen-gegen-eine-feste-gesundreferenz-erkennen)

> **Status, 2026-12-25: compiled, not connected.** The firmware builds the module, but nothing calls it: the node learns no health reference and sends no notice. It was tested on the PC only ([host test](../../tests/health_trend_test.cpp)), not on the board.

[The module](../../main/health_trend.hpp) processes one XYZ window per second with RMS, peak and kurtosis for each axis. A notice means that one feature moved persistently relative to an approved healthy run from the same measurement setup. Comparisons need a repeatable operating state, including comparable load and speed. Stage A continues to handle sudden changes and raw-data events. D2 produces notice starts and ends.

## Reference and trend

Use `fit_reference()` on a separate, reviewed recording. It fits a candidate from 30 to 86,400 usable windows. The caller supplies the input and one scratch float per usable window for the median, robust spread (1.4826 × MAD) and the two quantiles (1% and 99% by default). For each channel the scale is the larger of the robust spread and the center multiplied by the per-feature scale fraction, with a fallback of 10⁻⁹ when both give zero. The fraction defaults to 5% for RMS, peak and kurtosis. The mean of the clipped deviations during the healthy run becomes the bias. Capture, review and approval belong to the caller. A separate adaptive Stage A band can move independently of the approved reference.

The record carries a reference revision, accepted window count, sensor range, sensor and feature definition IDs, and a mount revision. A zero mount revision is a placeholder for integration. The detector starts after explicit approval or restoration of a compatible approved record. A change to current provenance invalidates the approval and clears the trend. Gaps, capture errors and saturation pause all trend updates and notice transitions. With good window quality, a non-finite feature pauses only its channel. The reference fit uses complete finite windows, as in Stage C.

The normalised deviation is rounded to signed Q8 and clipped before bias is subtracted. An EWMA follows the sustained level. Separate positive and negative CUSUMs accumulate deviations beyond the allowance. The defaults are an EWMA threshold of 4 scale units, clipping at 8, a CUSUM allowance of 4 and a decision interval of 120 scale units × windows, an EWMA weight of 2⁻⁸, and notices for both directions. These are replay values for bench verification. A notice begins after the same direction meets either start threshold for the configured number of consecutive usable windows. The default is one, with duration supplied by EWMA and CUSUM as in the prototype. The notice ends once the corresponding CUSUM reaches zero and the directional EWMA falls strictly below half the start threshold (rounded down to Q8).

Each edge carries the current window index, start window index, channel, direction, which statistic crossed its start threshold, and the signed fractional change estimated at the start. The size follows Stage C's larger of the absolute EWMA and the CUSUM estimate `allowance + sum / run_length` when CUSUM contributes. A zero center gives a NaN fractional change.

## Replay and restart

The [fixture generator](../../scripts/research/generate_health_trend_fixture.py) derives reference fields, notice edges and a signature of every integer trend state from `stage_c.py`. Host checks cover quiet, a step, a slow ramp, return, one NaN kurtosis sample between valid windows and a checkpoint with active notices. Under IEEE binary32 round-to-nearest-even, the float32 deviation and reciprocal, float64 quantile interpolation, Q8 conversion and integer detector state match the prototype for identical usable inputs and compatible fitting parameters. The C++ test checks fitted float values exactly and covers Q8 ties to even. The firmware source disables floating-point contraction. Notice magnitudes are calculated with float32 multiplication and division and compared within 10⁻⁶ absolute fractional change. Target FPU behaviour still needs bench verification.

Both v2 formats use explicit little-endian fields and a magic and format version. The last four bytes hold CRC-32/ISO-HDLC over all preceding bytes. The host test flips every bit of both records in isolation and checks that loading fails.

| Record | Shared fields before the channel data | Per channel | Total including CRC |
| --- | --- | --- | ---: |
| `D2RF` v2 | Magic, version, revision, accepted window count, provenance, quantile and parameters including three scale fractions | 24 B for center, spread, lo, hi, scale and bias | 296 B |
| `D2CP` v2 | Magic, version, reference revision, 64-bit capture epoch and last window index | 40 B for EWMA, CUSUMs, run lengths, minimum-duration counter and active notice fields | 388 B |

Reference-only restore loads the approved reference, recomputes reciprocals and starts the trend from zero. The caller must assign a new reference revision when it approves a different reference. A checkpoint resumes the trend only after that reference has been approved or loaded and both its revision and the capture epoch match. The restored window index is the last supplied window, so the caller resumes with the next one. An unreadable or incompatible checkpoint preserves the current approval and starts a fresh trend.

## ESP32-S3 resource budget

| Item | Per channel | Total |
| --- | ---: | ---: |
| In-memory reference, reciprocal and trend state | 64 B | 652 B including 76 B of shared fields |
| Reference payload for storage | 24 B | 296 B including 80 B of header, parameters and CRC |
| Checkpoint payload | 40 B | 388 B including 28 B of header and CRC |

The object and I/O sizes were checked with the ESP32-S3 compiler. The detector uses fixed-size storage. The caller provides a 40-byte input window and gets a fixed-capacity 148-byte notice result on the target. For a fit of 3,600 usable windows, budget approximately 144 kB for the caller's recording and 14.4 kB of scratch for the per-channel sort. Fit in a background task and measure its stack and duration separately.

The per-channel update runs one float32 normalisation and conversion to Q8, one integer EWMA and two CUSUMs. Notice edges also compute a fractional change and CUSUM starts use an integer division. The Xtensa disassembly has roughly 100 instructions on an ordinary channel update including the Picolibc rounding routine and its share of the window checks and result setup. Budget approximately 120–250 cycles per usable channel in this path, or 4.5–9.4 µs for all nine at 240 MHz with warm caches. Measure ordinary windows and windows with notice edges separately on the board.

## Integration after D1 and F3

- Feed D2 once per second in [`monitor::window()`](../../main/monitor.cpp), after the nine values are assembled and before publishing the window status. Carry quality from acquisition and processing for that window. Mark sample discontinuities and capture errors at the window that overlaps them, and derive saturation from native sample counts before resampling. Collect complete, finite windows for candidate fitting. Keep candidate capture and approval tied to one settings revision and operating state. Clear the trend when capture changes epoch. Use the monitor's window number for D2. Stamp each edge with the matching sample index (`stats.first_index`), completion time (`stats.done_us`) and capture epoch.
- Extend the versioned STATUS band group with the reference revision and whether the trend is ready, blocked or paused. The [Stage C layout proposal](../research/stage-c-prototype.md#frames) uses the channel's reserved bytes for EWMA, CUSUM up and CUSUM down in scale units and a bit for an active notice. Expose active direction in the monitor's status snapshot. Use a notice STATUS frame for each start or end with channel, direction, threshold cause, estimated change and the referenced start window. Publish validity with the held statistics for paused windows. Update replay and consumers with the same layout version.
- The proposed command `health capture <duration>` collects usable windows in a known operating state and returns a candidate ID and accepted window count. `health approve <candidate-id>` checks the candidate's provenance against current settings, persists it via the F3 store task, then applies it at a window boundary. `health discard` discards a pending candidate. Use a separate explicit action to remove a saved approval. Expose status and errors in `health`.
- Store the 296-byte reference in an atomic F3 record on approval or explicit removal and verify the checksum and provenance on load. Use reference-only restore on boot and start a fresh EWMA and CUSUM. Add future evidence such as load and speed before enabling multiple references or interpreting an unknown operating state.
- On the board, repeat quiet, step, ramp and return with the same load and speed. Verify start and end frames, reboot, a changed range or mount revision, gaps and saturation. Measure the incremental per-window cycles and confirm acquisition quality with D2 enabled.
