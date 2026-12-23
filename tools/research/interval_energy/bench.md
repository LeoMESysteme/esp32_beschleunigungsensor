# XYZ filter and Welch timing on a PC

[Energy budget](../../../docs/firmware/interval-energy-budget.md) · [Firmware measurements](../../../docs/firmware/ressourcen-und-optimierung.md#2-cpu-time-on-core-1) · [Benchmark](bench.py)

> **Status: a measurement on a PC, 2026-12-18.** It does not say how fast the ESP32-S3 is and does not enter the energy model as a time.

The energy budget looks for faster computing. This probe compares two ideas on a PC before anyone ports them: a filter with 16-bit coefficients, and a spectrum with a real instead of a complex FFT. Result: **the real FFT halves the time of the spectrum here and loses no accuracy that matters**. It now runs on the ESP in the cycle computation ([measured there](../../../docs/firmware/bearing-core.md#measured-on-the-board)). The 16-bit filter gives no answer on a PC, and it needs a wide accumulator.

Run from the repository root in an environment with NumPy and SciPy.

```powershell
python -B tools/research/interval_energy/bench.py --test
python -B tools/research/interval_energy/bench.py
```

## Results

2026-12-18, Intel Core i7-10700, Windows, Python 3.13.17, NumPy 2.5.5 and SciPy 1.18.1. Elapsed milliseconds per second of three-axis input. Each pass processes three seconds, including array allocation. The four cases run in turn, with five warm-up passes followed by 31 timed passes. FFT calls use one worker.

| Kernel | Median (ms) | 90th percentile (ms) | Repeat run: median / p90 (ms) |
| --- | ---: | ---: | ---: |
| Float32 FIR | 1.221 | 1.793 | 1.229 / 2.063 |
| Q15 coefficients, signed 16-bit input, 64-bit accumulation | 3.754 | 4.117 | 4.183 / 5.094 |
| Welch with full complex64 FFT | 1.118 | 1.634 | 1.249 / 2.460 |
| Welch with real float32 FFT | 0.544 | 0.918 | 0.508 / 1.249 |

The repeat run (same host, Python and libraries, later on 2026-12-18) passed the three checks and printed the same accuracy figures. The real transform reduced median Welch time by 51% and 59% on this host. The Q15 FIR is slower here only because NumPy has no fast 16-bit dot product with a wide accumulator; on the S3, ESP-DSP needs 307 instead of 432 cycles for a 256-tap dot product. The [energy budget](../../../docs/firmware/interval-energy-budget.md#compute-levers) uses times measured on the S3 instead. Keep the existing ESP-DSP float FIR as the baseline. A speedup on this PC cannot be applied to the firmware's 58.3 ms spectrum or 39.1 ms resampling times. Memory placement, PIE vector instructions, alignment, cache misses and SPI contention require measurements on the S3.

## What the probe computes

- A fixed seed (42) generates 80,000 signed samples per axis, uniformly distributed from −8192 through 8191 counts. The [firmware filter](../../../main/resampler_taps.hpp) provides 405 taps. As in [processing.cpp](../../../main/processing.cpp), the newest sample for output `n` is `floor(8n / 3)` and the phase is `8n mod 3`. Each axis gives 30,000 outputs at 10 kHz, with zero initial history and no trailing flush. This is 4.05 million useful multiply-accumulates per signal second across XYZ.
- The FIR timing includes history padding, making three 135-tap kernels and the dot products. Inputs and coefficient quantization are prepared outside the timer. The Q15 timer ends with the raw wide sum, before rescaling. No conversion to physical units runs in either case. The firmware SIMD path pads each kernel to 140 taps and aligns the ring. The host batches all outputs of a phase together.
- Both Welch variants take the same float32 output. [spectrum.cpp](../../../main/spectrum.cpp) uses a periodic 4096-point Hann window, hop 2048 and power averaging by segment end. There are 3, 5 and 5 segments per axis in the three consecutive seconds. The probe returns single-sided amplitudes with DC and Nyquist undoubled. Timings include window multiplication, conversion to complex input where needed, batched FFT, averaging and amplitude scaling. The firmware schedules one axis at a time. The probe omits peak selection, monitoring, I/O and startup.

## Accuracy and overflow

Compared with double-precision `scipy.signal.upfirdn` using the original float taps, float32 FIR error was 0.000299 RMS and 0.001732 peak counts. Q15 taps rounded to the nearest multiple of 1/32768 gave 0.440649 RMS and 1.911578 peak counts. The rescaled output kept its fractional part. A final integer rounding step would change the errors. Maximum amplitude difference between the two Welch paths was 0.000046 counts.

For signed 16-bit samples the largest phase bound is `32768 × sum(abs(quantized_taps)) = 2,251,685,888` across the three phases. It exceeds signed 32-bit range. The fixed-point probe widens before multiplication. A port needs a wide accumulator or explicit headroom and tests for clipping and weak tones. No fixed-point FFT was timed.

Three checks cover the rational sampling phases and overflow, amplitudes at DC, a bin-centred tone and Nyquist, and an impulse in two windows crossing a one-second boundary. The timed run also checks agreement between the two Welch paths. Random input measures arithmetic error on one fixture. Confirm passband ripple, rejection above 5 kHz and event decisions on real signals before changing the firmware.
