# Bearing core in C++

[Project overview](../../README.md) · [Order analysis design note](order-analysis-design.md) · [Result format and rules](../../tools/research/order_analysis/contract.md) · [Cycle result](zyklusergebnis.md)

> **Status, 2026-12-25: runs on the PC and, switched on by hand, in the background of the firmware.** It changes no trigger. Time, memory and accuracy were measured on the board with test pulses, not with a damaged bearing.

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

## Healthy reference: extra information, not connected

> **Status, 2026-12-23: tested on the PC only.** The firmware compiles `main/bearing_reference.cpp`, but no task calls it, nothing is saved and the shell does not know it.

It remembers how strong the line of each part was while the bearing was healthy, and says how far a new cycle stands above that. It is the [two-step rule](../research/bearing-detection-improvements.md#24-two-step-verdict-rise-over-the-learned-healthy-level-and-the-pattern-try-on-machine-data) with its limits unchanged.

**What it must not do.** On factory machines the learned level removed no false alarm and [delayed a real one by 8 days](../research/factory-bearing-data.md). Therefore:

- **It never suppresses, delays or weakens a finding** of the present rules. The module takes no finding to decide on and returns none.
- **It is worth a notice at most,** and only after a person has confirmed the reference.

| Step | Behaviour |
| --- | --- |
| Learn | the first 10 usable cycles of each speed band. A cycle with repaired pulses, a rejected one or one with a missing value is ignored. A complete band never changes again |
| Speed band | ±5 % around the speed of its first cycle, at most 6 bands. The factory data needed 1 to 3 on motors and pumps and up to 6 on slow machines |
| Confirm | a person confirms a version. Until then the values are computed, but marked *unconfirmed* and without a notice. The number of learning cycles with a finding is kept, so that the person sees a bearing that was already damaged. A band completed after the person looked needs its own confirmation |
| Compare | rise of each line in units of its spread (*changed* from 2.5, spread at least 2 dB), level against the learned level (*high* from 2 times, *low* below 0.3 times, then without a rise) |
| Speed outside all bands | *no band*, no values. With all 6 bands in use, a new speed is not learned |
| Bearing change | everything is forgotten and the version goes up. A late confirmation of the old version has no effect. Another setup (geometry, envelope band, axis, range) does the same |
| Saved form | 280 bytes with layout number and CRC-32. Damaged or newer data are refused and change nothing |

**Same results as Python:** 421 cycles from three pulp mill sequences and one synthetic sequence, 1,248 rises, largest difference 0.000006 (tolerance 0.0005). State, band and flags are equal in every cycle. The line levels of 12 spectra agree within 0.0005 dB. This compares C++ with Python, it does not show that the rule is useful. One difference is wanted: only a usable cycle opens a speed band here. In Python a rejected one can do so too, which shifts a band now and then. The comparison leaves rejected cycles out, so it does not cover this.

**Cost:** 276 bytes of RAM per bearing and axis. The compiler gives 2.3 KB of code and at most about 0.45 KB of stack when loading. Everything per cycle is float32. The time was not measured.

**Open before it is connected:**

- **The low level.** `signal_check` can also reject a cycle far below a learned level. With a reference learned on a loud machine that could hide a finding, so this module does not feed it.
- **Changing speeds.** A drive that passes many speeds can fill all bands with a few cycles each. Then no further speed is learned until the next version.
- **Version after lost data.** When the saved form is unreadable, counting starts again at 1.

## Memory

The caller provides the buffers. The core allocates nothing. The whole diagnosis in the background needs more, see [below](#measured-on-the-board).

| Buffer | Size |
| --- | ---: |
| Envelope, 106,496 float32 | 416 KiB |
| FFT, 65,538 float32 | 256 KiB |
| Sine table, 16,385 float32 | 64 KiB |
| **Total** | **736 KiB** |

- **The samples can lie in the envelope buffer.** They are then overwritten, and no second 416 KiB buffer is needed.
- **Pulse times** come on top with 8 bytes each: about 25 KiB for 1500 rpm and 12 pulses per revolution.
- **Placement:** PSRAM. 4,176 KiB are free beside the running firmware since the larger capture ring of 2026-12-24 (5,074 KiB before).
- **Stack and flash:** about 2.4 KiB of stack along the deepest call chain of the core, from the compiler's frame sizes and without library functions, and 21 KiB of code.

## Time on the ESP32-S3

**Measured: 0.44 s per axis** at 1500 rpm, 0.58 to 0.64 s beside a full-rate capture, see [below](#measured-on-the-board). The estimate before was:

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
python tools\research\detection_improvements\bearing_reference_cases.py --check
# Random windows, and the public recordings outside Git
python -I tools\research\order_analysis\bearing_core_compare.py --simulated 2000
python -I tools\research\order_analysis\bearing_core_compare.py --datasets docs\lokal\datasets
# Signal check: fixtures, public recordings, own recordings
python tools\research\order_analysis\signal_check_cases.py --check
python -I tools\research\order_analysis\signal_check_compare.py --datasets docs\lokal\datasets
python -I tools\research\order_analysis\signal_check_compare.py --recordings docs\lokal\shaker\messungen
```

The golden signals are simulated. No signal of a public data set is in Git.

## On the node: the diagnosis in the background

`main/shadow_cycle.cpp` runs the diagnosis beside a normal capture. **It is off after every start and changes no trigger, no learned band and no event.** Switch it on in the [shell](../usb-schnittstellen.md#bearing-diagnosis-on-trial):

```text
bearing geometry 9 7.94 39.04 0     balls, ball diameter mm, pitch diameter mm, contact angle
bearing pulses 1                    pulses per revolution at GPIO1 (pad D0), add "falling" for the other edge
bearing axes z                      one or several: z, xy, xyz
bearing on
bearing                             last result, vote, rejected cycles, cost
```

**One cycle:**

1. The capture task copies the raw blocks of one window (10.65 s) into PSRAM. That is all it does.
2. The MCPWM capture unit stamps every speed pulse with an 80 MHz counter.
3. A task below all others computes the [cycle result](zyklusergebnis.md) with the code of the PC replay, then the bearing core for each chosen axis.
4. The result goes out as a `0xE7` frame with a [bearing section](can-edge-protocol.md#4-section-bearing), kind 1 (shadow cycle).

**Pulses on the clock of the signal.** The sensor has its own oscillator. The one on the bench runs 0.6 % fast (26,826 Hz), and an order would be wrong by the same amount. The samples are not resampled again: the pulse times move to the clock of the samples instead (`main/pulse_track.cpp`). An order counts events per revolution, so it does not matter which clock counts both. A straight line through all 4,441 block times of the window gives the sensor rate. Two block times alone would be up to 0.05 % off, because a block is read up to one polling period late.

| Speed error | Largest value | Goal |
| --- | ---: | ---: |
| Simulated sensor 2.5 % slow to 2.4 % fast, 120 to 3000 rpm, irregular read times | below 0.01 % (limit of the [test](../../tests/shadow_test.cpp)) | 0.1 % |
| Board, rate of one window against the rate of the whole recording | 0.002 % | 0.1 % |

The board value holds for test pulses from the same crystal. A real sensor adds the spacing error of its teeth or magnets.

**Finding, vote and rejection:**

- A finding counts when **3 of the last 5 usable cycles** agree, per axis and part ([rule](../research/factory-bearing-data.md)). A measurement with repaired pulses has no vote. A changed bearing, band, axis or pulse setting starts the vote again.
- **Votes have no age.** Rejected cycles do not count, by design, so they push no old vote out either. After a long run of rejected cycles the next usable one is judged together with votes from before that run, which can be days old: an old finding can come back as a notice although the new cycle is clean, and *normal* can rest on old clean cycles. Look at the number of rejected cycles in a row and at the lines of the cycle itself.
- Rolling element and cage stay hints.
- **No diagnosis without a measured speed.** Such a cycle is sent as rejected, with the reason.
- `bearing` counts the rejected cycles, also those in a row: a node that rejects everything must not look healthy.
- The verdict in the frame is at most *notice*. It is *unknown* after a rejected cycle, with test pulses, and until every axis that the cycle could use has **3 usable measurements**: before that no finding is possible, so its absence says nothing. Only axes that the cycle itself could use count, so an old finding of a failed axis does not live on. How several axes and a healthy reference combine is still open.

**Test pulses without a speed sensor:** `bearing test 1500` drives GPIO1 itself and reads the pulses back through the same capture unit. The node refuses when something else drives the pin. Such results carry the flag *speed from the test generator* instead of *speed valid*, so no gateway takes them for a machine.

**Noise on the speed pin:** more than 64 edges in 10 ms, or more than 17,408 in a window (about 1,600 per second), disconnect the pin until the next window. The window is rejected and `bearing` names the noise. Outside a window the pin is always disconnected, so a wrong signal cannot keep the capture from reading the sensor.

**A result belongs to one capture.** Blocks of two captures never share a window. A result that is finished after its capture ended is dropped and counted as *not sent*.

### Caution lines of a bearing

Some bearings have an order close to a whole number of events per turn, where looseness has its lines too. With others the two races differ by a whole number. The rules then confuse parts more often, or miss a fault ([numbers per geometry](../bearing-diagnosis.md)). `bearing` shows this as soon as the geometry is set, before anybody trusts a finding. For a 6203-like bearing (`bearing geometry 8 6.747 28.5 0`):

```text
  Caution  outer order 3.053 is close to 3: a fault can be missed or look like looseness
  Caution  inner order 4.947 is close to 5: a fault can be missed or look like looseness
  Caution  ball order 1.994 is close to 2: a fault can be missed or look like looseness
  Caution  twice the ball order 3.987 is close to 4: a fault can be missed or look like looseness
```

The limit is 2.5 % of the order, for the distance of the two races 2.5 % of the outer race order. That is the size of slip and geometry error. The check is information only and changes no score. It gives the same warnings as `geometry_warnings()` in Python for 409 bearings ([test](../../tests/bearing_test.cpp)).

### Measured on the board

2026-12-23, test pulses at 1500 rpm, sensor at rest, full-rate capture over USB at the same time, windows back to back:

| Quantity | One axis | Three axes |
| --- | ---: | ---: |
| Features and spectra of all axes, per window | 2.9 s | 2.9 s |
| Bearing core | 0.59 to 0.64 s | 0.58 + 0.59 + 0.59 s |
| PSRAM while on, of 4,915 KB free (4,176 KB since the larger capture ring of 2026-12-24) | 3,125 KB | 3,957 KB |
| Internal RAM while on | about 30 KB | about 30 KB |
| Stack of the task never used, of 7,168 B | 2,080 B | 1,920 B |
| Copy of one block in the capture task, longest | 68 µs | 41 µs |
| FIFO overruns, bus errors, dropped blocks | 0 | 0 |

- **The capture does not notice it.** The buffer peak stays at 17 of 128 blocks, core 1 at 21 to 22 %.
- **Without a capture beside it** the same work takes 2.32 s, plus 0.44 s per axis. This is the figure for the interval mode.
- **Many pulses cost time.** With 60 pulses per revolution (1,500 per second) the bearing core takes 1.3 s per axis instead of 0.6 s, both beside a capture.
- **Back to back, one window in about 16 s:** 10.65 s collecting, then up to 5 s computing.
- **Same numbers as the PC**, five windows with three axes each: features against the [replay](zyklusergebnis.md) within 5e-6 (the SIMD filter rounds differently), scores against the Python reference within 0.13 dB. Repeat it with [`shadow_check.py`](../../tools/research/order_analysis/shadow_check.py).
- **Failures tried on the board:** no pulses, too many pulses, a capture shorter than a window, switching off during the computation, six times on and off. Each is rejected, counted or ended cleanly, and all PSRAM comes back.

The computing time matters for the [battery](interval-energy-budget.md). It was 10.9 s at first. Each step was profiled on the board, one axis, beside a capture:

| Step | Per window |
| --- | ---: |
| First version: complex FFT in PSRAM | 10.9 s |
| Real-input FFT, short stages in cache-sized parts | 6.0 s |
| No 64-bit divisions per sample | 5.8 s |
| SIMD filter with its history in internal RAM, float power sums | 4.7 s |
| FFT blocks in internal RAM, signal check block by block | 4.0 s |
| Long buffers read and written once and in order | 2.9 s |

**The memory was slow, not the arithmetic.** In the 4.0 s version the 36 long FFTs spent 0.16 s on arithmetic and 1.57 s on reading and writing PSRAM, because their eight parts share the same lines of the data cache. The results stay the same within 2e-6 of an exact transform.

## Still missing

1. **A real speed sensor** at the input of the carrier, and pulse times in the recordings (package 2).
2. **Saved settings.** Geometry, pulses and band are lost at a restart. They belong into the settings table and the setup protocol (package 8).
3. **Learned healthy level.** The [module](#healthy-reference-extra-information-not-connected) exists but is not connected. The check for a detached sensor needs the learned RMS of the axis. Without it that rule is off.
4. **A combined verdict** over several axes and the healthy reference. The bearing section is a [draft](can-edge-protocol.md#4-section-bearing), not yet agreed with the gateway owner.
5. **A damaged bearing on this sensor.** All findings on the board so far are test pulses on a sensor at rest, so *no finding* is the only result tested there.
