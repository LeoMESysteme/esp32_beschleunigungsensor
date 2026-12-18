# Inputs for order analysis

`inputs.load(path, rate=None, axis=0)` returns one axis of acceleration in g at
a nominal 10,000 samples/s, including DC. The axis index starts at zero.

## Full-rate XYZ

Supply the original file without a rate override. The [project reader](../../../scripts/window_stats.py)
checks the [capture](../../../docs/usb-schnittstellen.md) and converts continuous
RAW counts using the reported range and the firmware's 3/8 FIR resampler.
Monitoring clips cannot provide a continuous axis. The filter delays the signal
by 2.525 ms. Account for this and actual sensor clock drift before pairing XYZ
with real encoder timestamps.

Set `ORDER_QUIET_XYZ` to the local path of `stage3-quiet60-20261204.xyz` for the
optional integration test. The test compares the mean and AC RMS of the first
second against the device's STATS frame. The recording supplies background
noise only. Its X axis contains 601,440 output samples at 0.00528 g AC RMS.
The current reader rejects EVENT kind 3 in `prov-noise-150s.xyz`, so that
recording is excluded.

## Proposed CSV interchange for historical data

Export uniformly sampled, already calibrated channels as UTF-8 numeric columns,
one row per sample, without gaps or a column header. This example uses two axes.

```csv
# dataset_id=example
# rate_hz=24000
# unit=mg
# axes=x,y
# label=unknown
12.4,1012.3
11.8,1011.4
```

All axes share one required unit (`g`, `mg`, `m/s^2` or `m/s²`, with 1 g =
9.80665 m/s²). Supply `rate_hz` in the header or pass `rate` in Hz. Conflicting
rates are rejected. `inputs.metadata(path)` returns the leading key-value pairs
as strings. Keep sensor, calibration, bandwidth, mounting, operating conditions,
maintenance labels and synchronized encoder data with each dataset. Evaluate
each machine separately and keep records from a single run in one split.
Unlabelled data alone cannot establish fault sensitivity.

For rates other than 10 kHz, SciPy's polyphase FIR uses a Kaiser window
(β = 8) and constant endpoint extension. The rate ratio must be representable
within 1 ppm with both factors at most 10,000. Exclude boundary transients
and check source bandwidth before evaluating the 3 kHz resonance. Upsampling
cannot recover missing high frequencies.

## Synthetic model

`signals.simulate(order, seconds, rpm0, rpm1, ppr, seed, ...)` returns acceleration
in g and pulse times in seconds. The shaft ramps linearly in rpm. The model
adds a shaft sinusoid (`shaft_g`, 0.02 g peak by default), 0.01 g standard
deviation Gaussian noise and optionally a seeded, contiguous, mean-subtracted
segment of `background` in g. The background must span the requested duration.

`order=None` suppresses impacts. Otherwise impacts start at zero and recur
`order * (1 + slip)` times per revolution. Each excites a 3 kHz cosine with
initial `amplitude` in g, exponential decay time 0.7 ms and truncation at 7 ms.
These are test assumptions. `signals.impacts(order, seconds, rpm0, rpm1, ...)`
returns the impact train alone, so several faults can be added to one signal.
Both accept these fault keywords:

| Keyword | Meaning |
| --- | --- |
| `hits=(1, 0.5)` | Relative strength of successive impacts, repeated. At twice the ball spin order it models a rolling element defect that hits the outer and the inner race in turn |
| `zone=(order, width_deg)` | Load zone: the strength follows a raised cosine clipped to this width, once per turn of the given order. Use order 1 for an inner race fault and the cage order for a rolling element. A width of 360 gives the smooth modulation (1 + cos) / 2 |
| `modulation=(order, depth)` | Smooth modulation of the strength: 1 − depth/2 + depth/2 · cos, once per turn of the given order. Depth 1 equals a zone of 360° |
| `band_limited=True` | Samples the impacts at eight times the rate and decimates with a low-pass, as a sensor with an anti-aliasing filter does. It removes the beat lines described below. The study uses it only in `sampling.csv`; as the default it would remove the constant-speed caveat of the design note, at the cost of new numbers in every table |
| `slip_sigma`, `slip_walk` | Random part of each impact interval as a fraction of it, accumulated as a random walk or independent per impact |

Encoder edges receive Gaussian timestamp noise (standard deviation `jitter_us`),
are clipped to the interval and are independently removed with probability
`missing`. `pulse_offset` in [0, 1) moves the first edge away from t = 0 by
that part of a pulse spacing; the study draws it at random per seed. Crossing
edges raise an error. Pulse corruption leaves acceleration unchanged.

The impact response starts abruptly and is sampled without an anti-aliasing
filter. When the impact period is a whole fraction of a sample count, for
example 90 Hz impacts repeating every 1000 samples, the sampled pattern beats
and adds an envelope line at that beat (10 Hz here, which is the cage order of
the default geometry at 1500 rpm). Use a small `slip` or a speed ramp to avoid
this artefact. The study does.
