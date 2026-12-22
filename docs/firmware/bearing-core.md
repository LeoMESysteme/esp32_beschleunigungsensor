# Bearing core in C++

[Project overview](../../README.md) · [Order analysis design note](order-analysis-design.md) · [Result format and rules](../../tools/research/order_analysis/contract.md) · [Cycle result](zyklusergebnis.md)

> **Status, 2026-12-22: runs on the PC and compiles for the ESP32-S3. The running firmware does not call it.** Time and accuracy on the board are not measured.

`main/bearing.cpp` turns one cycle window into a bearing diagnosis. It is the algorithmic part of the work packages 3, 5 and 6 of the [design note](order-analysis-design.md#11-work-packages-for-the-c-implementation).

- **Input:** one axis in g at 10 kHz (up to 106,496 samples), the pulse times in seconds, pulses per revolution, the bearing geometry and the envelope band (default 2–4 kHz).
- **Output:** state and reason, mean speed, repaired pulses, and for outer race, inner race, rolling element and cage the order, score in dB, confidence, suspect flag and the owner of the line. The envelope order spectrum stays in the work buffer.
- **Reference:** `analyse(..., whole_orders="remove")` in [analysis.py](../../tools/research/order_analysis/analysis.py). The scoring rules are in `main/bearing_rules.cpp`, section by section as in the [contract](../../tools/research/order_analysis/contract.md#scoring-rules).

## Accuracy against Python

Both sides get the same float32 samples and the same pulse times. The tolerances were fixed before the first comparison and are at the top of [bearing_test.cpp](../../tests/bearing_test.cpp).

| Test | Windows | Same state and verdict | Largest score difference | Tolerance |
| --- | ---: | ---: | ---: | ---: |
| Rules alone, from the spectra of `rule_cases.json` and `examples/` | 12 | 12 | 0.0005 dB | 0.001 dB |
| Golden signals: five geometries, faults, ramps, missing pulses, invalid inputs | 33 | 33 | 0.099 dB | 0.1 dB |
| Random simulated windows, 100 to 3000 rpm | 2000 | 2000 | 0.31 dB, 48 of 7908 scores above 0.1 dB | none |
| CWRU | 8 | 8 | 0.09 dB | none |
| Ottawa, varying speed | 120 | 119 | 0.04 dB | none |
| UORED | 60 | 60 | 0.05 dB | none |
| Paderborn (CC BY-NC 4.0) | 240 | 239 | 0.08 dB | none |

- **"Same verdict"** means the same suspects. The two different recordings lie on the 16 dB limit: 15.997 against 16.001 dB, and 16.013 against 15.986 dB.
- **The table compares C++ with Python, not with the truth.** How often the method itself is right is in [real bearing data](../research/real-bearing-data.md).
- **The first run failed one golden case:** 0.17 dB at 120 rpm with 21 revolutions. The cause was the FFT with only 2048 points, see below. The FFT now has at least 4096 points, and the tolerance is unchanged. The margin is thin: the largest golden difference is 0.099 dB.

## Steps that differ from Python

| Step | Python | C++ | Largest effect on the golden scores |
| --- | --- | --- | ---: |
| Envelope | Hilbert transform by an FFT over the window | Hilbert filter with 63 taps, accurate from 500 to 4500 Hz | 0.05 dB |
| Angle grid | 128 points per revolution | power of two from 4096 to 65,536 points over the same revolutions | 0.10 dB |
| Whole orders | mean revolution subtracted | whole-order bins set to zero, then the Hann window in the frequency domain | none, the two are equal on the same grid |
| Hann window | symmetric | periodic | 0.01 dB |
| Precision | float64 | float32 in the sample loops, float64 for pulse times and line orders | not separated |

- **The rest is the same:** pulse check and repair, the eighth-order filters forward and backward with their start values, linear interpolation, and all pattern rules.
- **Why the grid matters at few revolutions.** The window edges disturb the whole-order bins by about 1 / points, and the floor is the median of few lines. At 21 revolutions Python with 128 points per revolution is itself 0.09 dB away from its own fine-grid limit.
- **Band limits.** The core rejects an envelope band outside 500 to 4500 Hz. Python accepts any band below 5 kHz.
- **Not computed:** the raw order spectrum, which is for display only.

## Unusable measurements are rejected first

`main/signal_check.cpp` looks at the raw counts of each axis at the sensor rate, before the resampler. `bearing::diagnose()` scores a window only when the check found nothing. Otherwise the result is `invalid`, names the problems and has no scores. The rules and limits are those of the [rejection study](../research/bearing-detection-improvements.md#22-unusable-cycle-rejection-adopt), unchanged:

| Problem | Rule |
| --- | --- |
| Clipped | more than 0.05 % of the samples at 98 % of the full scale or above |
| Dropout | the same value for 3 ms (80 samples) or longer |
| Flat | not a single change in the window |
| Far below the learned level | RMS below 0.3 times the learned healthy RMS, if there is one |
| Single knock | the largest 50 ms peak is more than 6 times the median peak, and at most 3 blocks reach half of it |
| Speed | the pulse check of the core fails, or the speed leaves the configured range (`min_rpm`, `max_rpm`) |

**C++ against Python:** equal problems and equal counts in all 3,828 windows below. 27 golden cases sit on both sides of the limits. Seven deliberate faults in the code each made that test fail.

**Do the limits hold at 26.67 kHz?** They were chosen at 10 kHz, and the raw counts also contain the band above 5 kHz. The criteria were written into [signal_check_compare.py](../../tools/research/order_analysis/signal_check_compare.py) before the first run.

| Windows | Rejected | Criterion |
| --- | ---: | --- |
| Public recordings, healthy and damaged, unchanged | 0 of 361 | at most 2.2 %, met |
| Own shaker recordings, all axes | 0 of 408 | |
| Own recording of a still sensor | 0 of 15 | |
| Clipped at half of the peak | 339 of 361 (94 %) | at least 90 %, met |
| Detached sensor | 361 of 361 | at least 90 %, met |
| Value held for 5, 20 or 100 ms | 361 of 361 each | at least 90 %, met |
| One knock of 10 times the peak | 361 of 361 | at least 90 %, met |
| One knock of 5 times the peak | 356 of 361 | reported only |

The disturbances are artificial, except for two own recordings of taps: 9 of 84 and 30 of 72 axis windows were rejected.

**What it does not catch or gets wrong:**

- **Short clipping.** On the Ottawa recordings only 40 of 60 clipped windows were rejected, because few samples reach the rail. Whether those windows still give the right diagnosis was not tested.
- **Small knocks.** The study found that a knock up to 3 times the peak can change the verdict and mostly passes.
- **Regular impacts more than about 3 s apart look like a single knock.** A window of 10.65 s then holds three or fewer. In the tap recording with one knock every 3 s this rejected 30 of 72 axis windows. A machine that works in such strokes would often get no diagnosis. The node should therefore report a run of rejected cycles instead of staying silent.
- **One axis at a time.** The caller passes the problems of the axis it diagnoses.

**Cost:** 928 bytes per axis and about 0.9 KiB of stack. *Estimated* 20 to 50 ms per axis on the ESP32-S3, from about 15 integer operations per sample at 1 to 3 cycles each. It runs while the samples arrive.

`cycle::Processor` feeds all three axes and offers `signal_report(axis)`. `cycle::add_axis()` puts the problems and the diagnosis into the [bearing section](can-edge-protocol.md#4-section-bearing) of the cycle result.

## Memory

The caller provides the buffers. The core allocates nothing.

| Buffer | Size |
| --- | ---: |
| Envelope, 106,496 float32 | 416 KiB |
| FFT, 65,538 float32 | 256 KiB |
| Sine table, 16,385 float32 | 64 KiB |
| **Total** | **736 KiB** |

- **The samples can lie in the envelope buffer.** They are then overwritten, and no second 416 KiB buffer is needed.
- **Pulse times** come on top with 8 bytes each: about 25 KiB for 1500 rpm and 12 pulses per revolution.
- **Placement:** PSRAM. The design note reports 5,074 KiB free beside the running firmware.
- **Stack and flash:** about 2.4 KiB of stack along the deepest call chain of the core, from the compiler's frame sizes and without library functions, and 21 KiB of code. The linker drops the code from today's image because nothing calls it.

## Estimated time on the ESP32-S3

Counted from the loops, for one axis and 10.65 s at 1500 rpm (32,768 points):

| Part | Float operations |
| --- | ---: |
| Band-pass and low-pass, 72 per sample each | 15.3 million |
| Hilbert filter and magnitude, 51 per sample, plus one square root | 5.4 million |
| Mean, angle resampling, FFT, window | 1.9 million |
| **Total** | **about 22.6 million** |

- **Estimate: 0.2 to 0.5 s per axis,** *assuming* 2 to 5 clock cycles per operation at 240 MHz including memory access. This is not a measurement. The design note estimated 0.77 s for the same steps without the resampling to 10 kHz.
- **At 3000 rpm** the FFT has 65,536 points and the total rises to about 24.6 million operations.
- **On the development PC** one window takes 12 ms. This says nothing about the ESP32-S3.

## Run the tests

```powershell
# All host tests, among them the golden comparison. -Keep leaves the tools in build-host\
powershell -ExecutionPolicy Bypass -File scripts\check_setup.ps1 -Keep
# Are the fixtures current?
python tools\research\order_analysis\bearing_core_cases.py --check
# Random windows, and the public recordings outside Git
python -I tools\research\order_analysis\bearing_core_compare.py --simulated 2000
python -I tools\research\order_analysis\bearing_core_compare.py --datasets docs\lokal\datasets
# Signal check: fixtures, public recordings, own recordings
python tools\research\order_analysis\signal_check_cases.py --check
python -I tools\research\order_analysis\signal_check_compare.py --datasets docs\lokal\datasets
python -I tools\research\order_analysis\signal_check_compare.py --recordings docs\lokal\shaker\messungen
```

The golden signals are simulated. No signal of a public data set is in Git.

## Missing before it runs on the node

1. **Pulse times.** Package 1 (capture on GPIO1) and package 2 (pulse track in recordings) do not exist yet.
2. **Samples at 10 kHz.** Someone has to resample the stored window of the chosen axis to 10 kHz in g. The core assumes exactly 10 kHz on the clock of the pulse times, so the measured sensor rate has to go in before.
3. **Learned healthy level.** The check for a detached sensor needs the learned RMS of the axis from the health reference. Without it that rule is off.
4. **Rolling element and cage as hints** (section 2.1, rule 3). The core still returns `suspect` for both, like Python. `cycle::add_axis()` turns it into a hint with at most 25 % confidence. The combined verdict is still open.
5. **Settings:** geometry, pulses per revolution and band (package 8). The section in the cycle result exists as a [draft](can-edge-protocol.md#4-section-bearing) with encoder and reader (package 7), not yet agreed with the gateway owner.
6. **Measurement on the board:** time, PSRAM placement and stack (package 9).
