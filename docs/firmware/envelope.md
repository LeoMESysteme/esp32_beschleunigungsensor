# Envelope analysis

## In short

D4 measures recurring modulation in one calibrated 10 kHz vibration axis. It reports the line frequency, strength and persistence in the envelope of a selected resonance band. Four optional narrow envelope bands can reveal weak lines alongside the broad search. A persistent line or harmonic series supports an observation with an open cause. The module is compiled during the firmware build. Capture, calibration, storage and notice delivery are follow-up work.

## Signal and results

- Select a carrier within 100–4500 Hz with at least 100 Hz bandwidth. The analyzer subtracts the first sample and isolates the carrier with two Butterworth band-pass biquads. A 2.5 kHz I/Q mixer shifts the positive-frequency band into −2400 to 2000 Hz. The mirrored frequencies are at least 2600 Hz from DC after the shift. A 14th-order elliptic low-pass runs on each component, with 0.02 dB passband ripple through 2400 Hz and about 100 dB of image rejection from 2600 Hz.
- The envelope is twice the magnitude of the filtered I/Q pair. The factor of two restores the amplitude of the carrier after mixing. Image rejection before the magnitude prevents the folded carrier harmonics that real rectification produced. An eighth-order 400 Hz Butterworth low-pass then limits the envelope before reduction to 1 kHz. It attenuates 650 Hz by about 34 dB and 895 Hz by 57 dB. Multiple strong tones can still interact in the magnitude and yield additional lines. Set the peak and band thresholds using I/Q calibration clips.
- The first 100 ms are reserved for filter settling. Every subsequent complete second produces a mean-removed, Hann-windowed spectrum. The 1000-point window is padded to 1024 for the FFT. Bin spacing is 0.977 Hz and the one-second window sets the frequency resolution. Peak frequencies use three-bin interpolation. Peak strength is the RMS over five bins in m/s². Narrow band strength integrates spectral power over bins in the half-open interval configured for that band.
- The broad search keeps up to six peaks from 10–350 Hz, ranked by strength after a local prominence check and a configurable RMS floor. Each narrow band has its own RMS floor, and can track a line below the broad floor. Three consecutive windows matched within 1.5 Hz establish persistence. Starting with the strongest current broad peak, each peak takes the nearest available prior peak. Each prior peak can extend one track. A peak that drops out of the retained set starts a new track if it returns.
- One persistent broad line yields a provisional repetition estimate with single-line evidence. It could be a higher harmonic. With several persistent broad lines, the lowest measured line is the repetition estimate if every other line fits its second through fifth harmonic. The tolerance is the greater of 1.5 Hz and half a bin multiplied by the sum of the harmonic number and one. It ranges from 1.5 Hz for the second harmonic to 2.93 Hz for the fifth. The result also reports spacing between the two lowest persistent lines and how many higher harmonics matched. For example, 210 and 315 Hz give about 105 Hz spacing with ambiguous evidence. For a harmonic series and an independently known number of repetitions per shaft turn, the module can estimate shaft speed in RPM. A fault hypothesis requires synchronized speed and confirmed bearing orders. This module reports spectral evidence and leaves the cause open.
- The caller supplies sample indices in a single 10 kHz acquisition epoch. Gaps, rewinds and non-finite samples discard the partial window, filter state and persistence. Call `reset()` on a new epoch, overrange or an acquisition quality failure even when indices remain contiguous. A fully valid window resumes after the settling period and the next complete second. Keep quality flags with the clip to distinguish invalid coverage from a valid window without a persistent line.

## Replay limits

The [reference replay](../research/detection-improvements.md#semi-synthetic-narrowband-fault-wheel-impacts-and-state-changes) injects a 2.7 kHz carrier with 105 Hz modulation and 60% modulation depth into a recorded quiet X axis before resampling. The injection ramps for 27 seconds. The table shows first-hit latency from onset for the reference scoring rules, in seconds.

| Final carrier amplitude (m/s²) | Stage A window and fast peak | Welch 2400–3200 Hz | Welch 2680–2720 Hz | Research rectified 102–108 Hz | D4 I/Q 102–108 Hz | D3 standard 2400–4500 Hz |
| ---: | --- | ---: | ---: | ---: | ---: | --- |
| 0 (control) | — | — | — | — | — | — |
| 0.002 | — | — | — | — | — | — |
| 0.005 | — | — | 25 | — | — | — |
| 0.012 | — | 23 | 16 | 25 | 25.1 | — |

The D3 column uses [D3 Welch band values](../research/band-energy-shadow.md#simulated-growing-tone), their own 30-second reference and both the 0% and 25% relative floors. The narrower 2680–2720 Hz result relies on prior knowledge of the carrier. Each method uses a threshold fitted to its own noise distribution. Stage A remained quiet at these amplitudes, so a finite lead over Stage A was unavailable. The null control yielded zero episodes in 29 s, and the injected runs each offer only 1 s of clean exposure in the scored interval. Field sensitivity and false-alarm rates remain unknown. The D4 replay uses its actual window clock, whose first complete window ends at 1.1 s after the 100 ms settling period. The 25.1 s result is a per-window threshold crossing. The firmware also tracks three-window persistence.

The [fixture generator](../../scripts/research/generate_envelope_fixture.py) uses SciPy for the firmware filter reference and NumPy for the FFT. Python and C++ check 122 steady-tone cases, including 2450 Hz, 3010 Hz, a 7 Hz sweep of the default carrier band and tones near the supported carrier limits. All stay below the 0.003 m/s² peak floor. The Python check also compares the regenerated fixture byte for byte. The host checks cover the 105 Hz line, weak lines in narrow bands, a detuned fifth harmonic on each side of the tolerance, ambiguous harmonics, startup, a single impact, a data gap and a speed change. Run the Python tests with NumPy and SciPy installed. Set `D4_QUIET_RECORDING` to the 60 s reference capture from the research report if it is stored outside `docs/lokal/aufnahmen/`. The host test uses the committed compact fixture.

## Resource budget at 10 kHz

| Resource | ESP32-S3, one axis and one carrier |
| --- | --- |
| Analyzer state | 17,064 B (16.7 KiB), measured with the Xtensa compiler. Includes 8 KiB for the in-place complex FFT, 4 KiB for twiddles and 4,000 B for the Hann window. |
| Dynamic memory | 0 B inside the module. Place the instance in caller-owned static storage or allocate it once in the future worker. |
| Processing stack | Roughly 0.5 KiB for the module's own processing frames from GCC stack reports. Library calls and the result receiver need additional headroom. |
| CPU | Estimated 20–55 ms per second at 240 MHz, about 2–5.5% of one core. The 20 biquads × 10,000 samples, I/Q mixing and magnitude, decimation, 5,120-butterfly FFT and peak analysis are estimated at roughly five million Xtensa instructions. The range assumes 1–2.5 effective cycles per instruction with buffers in internal RAM. |

The FFT and the entire peak search run in the `push()` call that finishes the window. Measure that block separately from ordinary blocks. The build compiles the object into the main component archive. The linker can discard the unused module until the first caller is added. CPU, cache stalls and the peak stack use still need on-board measurement.

## Remaining integration

Wire the module into capture after F3 and D1.

1. **Calibration.** Collect complete healthy and suspect control clips across axes and plausible carrier bands for each mounting and operating state. Compare resonance energy, line-to-noise ratio and stability in independent clips. Approve an axis, carrier edges, narrow bands and their thresholds on calibration material, then verify on held-out clips. Start in observation mode.
2. **Capture.** Tap the selected calibrated axis at the 10 kHz resampler output in [processing.cpp](../../main/processing.cpp) alongside statistics and Welch publication. In `push_input`, the current zero-based sample index is `outputs` before it is incremented. On complete eligible clips, feed the axis in blocks with its absolute 10 kHz sample index and acquisition epoch. A worker can consume existing clip blocks, or the capture path can stage a small axis block. Account for FIFO, tag, resampler and stream errors, clipping, and clip aborts before feeding. Time the window-closing work or hand it to the worker before enabling sustained capture. Keep Stage A in charge of event and learning decisions.
3. **Notice.** Use a versioned observation containing the acquisition epoch, sample range, clip reference, axis, carrier and narrow band edges, calibration revision and data quality. Include peak Hz, RMS in m/s², spacing, harmonic count and persistent windows. Mark repetition and shaft speed explicitly as estimates and include the basis for any shaft speed. Show ambiguous evidence with the observed lines. Mark missing coverage and retain it with the notice context. Check diagnostic hypotheses at the gateway using synchronized speed and confirmed bearing geometry.

This is a proposed decoded payload. Sample indices use an inclusive start and an exclusive end. Use null for an unavailable estimate and omit inactive narrow bands.

```json
{
  "kind": "envelope_observation",
  "version": 1,
  "epoch": 2,
  "first_sample": 21000,
  "end_sample": 31000,
  "clip_ref": 7,
  "axis": "x",
  "carrier_hz": [2400, 3200],
  "calibration_rev": 1,
  "quality": "valid",
  "evidence": "single_line",
  "peaks": [{"hz": 105.0, "rms_m_s2": 0.014, "windows": 3}],
  "narrow": [{"band_hz": [102, 108], "rms_m_s2": 0.014, "peak_hz": 105.0, "windows": 3}],
  "peak_spacing_hz": null,
  "harmonic_count": 0,
  "estimated_repetition_hz": 105.0,
  "estimated_shaft_rpm": null
}
```
