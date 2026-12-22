# Inputs for the Stage A threshold study

[The study, explained](../../../docs/firmware/impact-threshold-explained.md) · [Study note](../../../docs/firmware/impact-threshold-study.md) · [Generator](datasets.py) · [Rules](rules.py)

This page describes the data behind the impact threshold study of 2026-12-18: how the synthetic windows are generated, which options the study used and what is only assumed. Read it before you rerun the study or judge its numbers.

[The design](../../../docs/firmware/baseline-v2-design.md#known-limit-recurring-impacts-of-varying-strength) reports the standard deviation of knock peaks divided by their mean. The generator uses that same definition for the injected amplitudes. Keep scenario selection separate from confirmation on recordings.

Each row holds one second of AC RMS and peak (both in m/s²), followed by Pearson kurtosis (dimensionless, about 3 for Gaussian noise). Each column takes its own maximum across X, Y and Z. Maxima may come from different axes. This reduction loses directional information and can hide a change on a quiet axis.

## Synthetic assumptions

- `synthetic(seed, seconds, period=3, spread=0.5, vibration=1.0, load_step=False)` returns a NumPy array with shape `(seconds, 3)`. The seed controls all draws. Each axis independently draws uniform RMS from 0.028 to 0.032 m/s², peak/RMS from 3.5 to 4.5, and kurtosis from 2.9 to 3.1. Zero vibration gives three zeros. The vibration multiplier scales RMS and peak. A load step doubles this multiplier from row `seconds // 2` inclusive.
- Positive integer periods place hits at zero-based rows 0, period, twice period and so on. Use `None` for vibration alone. Pulse peaks have a lognormal distribution with mean 1 m/s². For coefficient of variation `spread`, the log variance is `v = log(1 + spread²)` and the log mean is `-v / 2`. The peak observed after mixing can exceed the pulse peak. No sensor clipping or timing jitter is simulated.
- `strike(row, amplitude)` returns a new row using the same pulse law with a specified peak in m/s². The effective background is the triple of maxima. Assume independent, symmetric pulses occupying 20 of 10,000 samples (duty d = 0.002). For background variance B = RMS² and pulse variance I = d × amplitude², the new variance is B + I. Divide the fourth moment `kurtosis × B² + 6 × B × I + d × amplitude⁴` by `(B + I)²` for kurtosis. Approximate the peak by the larger of the two peaks. This models window statistics only. It cannot resolve subwindow timing or actual impact waveforms.

### Options used by the study

The first generator above is too kind to a threshold rule: its uniform background has no tails, so a quiet run can never give a false event, and its impacts always fall into every `period`-th window. [The study](../../../docs/firmware/impact-threshold-study.md) therefore uses these keyword options. The defaults keep the first generator unchanged.

- `noise="gaussian"` models the window statistics of stationary Gaussian noise with 10,000 samples per window. The level is `0.05 × vibration` m/s² RMS, the quiet bench value. Per axis, RMS scatters by 1/√20000 (0.7 %), the peak is `level × (3.89 + G / 3.89)` with a standard Gumbel variable `G` (the largest of 10,000 absolute Gaussian samples), and kurtosis is `3 + N(0, √(24/10000))` plus the fourth-power share of the peak sample. Each feature takes the maximum of three such axes. The result has center 0.050 / 0.21 / 3.04 and a spread of 0.5 % / 6.9 % / 1.2 % of the center. The 70 min quiet recording has 0.049 / 0.198 / 3.006 and 0.72 % / 6.9 % / 1.6 % on the X axis ([compact learned set](../../../docs/research/compact-learned-set.md#what-the-learned-set-must-deliver)). **Assumption:** real machine vibration is not stationary Gaussian noise; only the quiet bench is known to look like this.
- `swing` multiplies the level by `1 + swing × sin(2π t / 47 s)`, a slow load cycle. `load_step=True` doubles the level from row `seconds // 2`. A sequence of `(share of the run, factor)` gives several level steps relative to the start, for example `((0.4, 2.0), (0.6, 1.0))`.
- `jitter` (standard deviation in s) or a non-integer `period` place the impacts in time: `t = phase + n × period + N(0, jitter)` with a random phase, and the impact goes to window `floor(t)`. The impacts then drift through the windows, the gaps between impact windows vary, and two impacts can share a window. An impact is never split between two windows (**assumption**; a real impact at a window edge leaves its ring-down in the next window).
- `law` selects the distribution of the impact peaks, all with mean 1 m/s² and coefficient of variation `spread`: `"lognormal"`, `"gamma"`, `"uniform"`, `"mix"` (70 % soft and 30 % hard impacts of two fixed sizes) or `"mix3"` (three fixed sizes with 50 %, 38 % and 12 %). Two tuple laws leave the mean of 1 m/s²: `("hard", share, ratio)` multiplies a random share of log-normal impacts by `ratio` (with `spread=0` two fixed sizes), and `("logt", dof)` draws the log strength from a Student t distribution with the variance of the log-normal law, which gives a heavier tail.
- `drift=(amplitude, period in s)` multiplies the impact peaks by `1 + amplitude × sin(2π t / period)`.
- `hits=True` also returns the mask of the impact windows.

The documented knock check gives little to calibrate against: a knock about every 3 s, peaks that vary by 33 to 65 % per axis, 2 min of learning and 2 min armed. The study spans that range (`spread` 0.33, 0.5 and 0.65) and adds periods of 5 and 8 s. The impact size relative to the noise, the pulse duty of 0.002 and the log-normal law are **assumptions**. The fixed duty makes RMS and kurtosis of an impact window a function of its peak and the background alone, and it limits kurtosis to 500. Real impacts differ in duration, so their three features vary more independently than here.

## Capture requirements

`recorded(path)` reads [XYZ](../../../docs/usb-schnittstellen.md#baseline-status) through [capture_xyz](../../../scripts/capture_xyz.py), [window_stats](../../../scripts/window_stats.py) and [events](../../../scripts/events.py). Both full and monitoring captures require the final STATUS, one configuration, uninterrupted 10 kHz STATS from sample zero, 10,000 samples per window, zero drops and one complete baseline v2 group per window. Missing groups invalidate the input even if transport backpressure alone caused the omission. All nine features must be finite and nonnegative. The reader uses device statistics directly and does not check them against raw samples.

Use `recorded(path, per_axis=True)` for shape `(windows, 3, 3)` with axes X/Y/Z first and features second. Both modes retain the learning phase. No rows are removed or interpolated. The following offsets are zero-based, from the recorded band headers. The first learning row is 0 with one learned window and no restored band.

| Local capture | Rows | Configured learn time (s) | First armed row |
| --- | ---: | ---: | ---: |
| v2a-quiet-70min | 4216 | 600 | 601 |
| abnahme-a-klopfen-20261216-135050 | 256 | 120 | 121 |
| abnahme-a-fensterprobe-20261216-134700 | 60 | 30 | 31 |
| abnahme-a-fensterprobe-20261216-134832 | 60 | 30 | 31 |

Run `python -m unittest discover -s tools/research/impact_threshold` from the repository root with the project's NumPy environment. The tests generate their own XYZ frames and need no recording.
