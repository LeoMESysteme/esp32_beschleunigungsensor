# Improving vibration fault detection

[Project overview](../../README.md) · [Improving fault detection, in plain words](../firmware/fehlererkennung-verbessern.md) · [Event detection](../firmware/ereigniserkennung.md) · [Baseline v2 design](../firmware/baseline-v2-design.md) · [Deployment profiles](../firmware/einsatzprofile.md)

**Research decision report · 11 December 2026 · Baseline v2 Stage A**

> [!NOTE]
> **How to read this report.** This is the detailed reference. New to signal processing? Start with the [plain-language summary and the project's assessment](../firmware/fehlererkennung-verbessern.md).
>
> - **Measured** means an offline replay of recordings or public datasets with the scripts in `scripts/research/`, not a test on the device.
> - **Calculated** means a formula or cost model for the ESP32-S3 that still needs a measurement on the board.
> - **Literature** means published specifications, tests and standards. **Proposed** means a setting or test input chosen for this study.
> - The samples are small, so read the results as a direction, not as thresholds. [Strength of the evidence](../firmware/fehlererkennung-verbessern.md#how-strong-is-the-evidence)
> - Stage names follow the [design note](../firmware/baseline-v2-design.md#9-stages-and-acceptance): the fixed health reference is stage C.

## Recommendation

1. **Keep the local impact trigger and add a few spectral band scores in shadow mode.** On CITEF's rail-inspired bearing rig, a single carrier band flagged all 56 held-out fault windows, compared with 6 of 56 for the time-domain band. Start by logging a few interpretable band values and the operating context. Keep the existing event limits while collecting representative runs.
2. **Learn by operating state and keep a separate, fixed health reference.** In the quiet-trace drift replay, continuous Stage A absorbed about 83–100% of the injected change over three hours and raised no alarm with the default RMS floor. Start with a per-state EWMA, shown as a health notice. Calibrate its false-alarm rate on service data before enabling operator alerts.
3. **Put order tracking, track-position correlation and diagnostic labels on CAN Edge first.** A variable-rate impact replay benefits from wheel phase. In two real Rail-VIVID passes, lowering a vibration threshold alone gave too many unmatched candidates for a useful track alarm. Preserve raw snippets and match recurrence across wheel rotations, vehicles or passes.
4. **Validate the mounting point and measurement range first for axleboxes.** The IIS3DWB is a candidate for carbody and many bogie measurements. Full-scale wheel-flat experiments exceeded ±16 g. Use a high-range reference accelerometer alongside the node on the intended axlebox before choosing the deployed sensor.

For a node with only its accelerometer, prioritize local impact capture, selected frequency bands and a fixed health comparison. Use repeating impacts as a diagnostic hint and assign a likely cause only when the vibration supports it. [Accelerometer-only operation](#accelerometer-only-operation)

The detection and false-alarm results below are **offline measurements**. Resource numbers marked **calculated** are models for the ESP32-S3. **Literature** identifies published specifications, tests and standards. **Proposed** identifies design settings or targets for field validation.

| Evidence | Decision it supports |
| --- | --- |
| Five local XYZ recordings | Preserve fast capture and validate parser, window timing and replay against the existing signal chain. |
| Synthetic signals on a real quiet recording | Separate sensitivity to a narrowband carrier, rotation-locked impacts, drift and normal state changes. |
| CITEF and CWRU bearing rigs | Compare features on real, seeded bearing faults at fixed operating points. |
| Rail-VIVID controlled field passes | Measure surveyed-site coverage and the cost of lowering thresholds for track screening. |

## Baseline and evaluation

The Stage A window detector uses RMS, peak and kurtosis on each axis. Each channel learns a median, a spread of 1.4826 × MAD and outer quantiles at 1−q and q. The upper trigger is `max(hi + k × spread, floor)`. The lower trigger is active only when the floor is positive and the center is at or above it. During an event the thresholds are held. Otherwise the continuous learner adds values that lie inside the release lines. The horizon limits the number of **accepted values per channel**, so it can span more time than its nominal length when the learner excludes windows. [Design note](../firmware/baseline-v2-design.md#4-definitions) · [Firmware](../../main/monitor.cpp) · [Reference model](../../scripts/events.py)

The **calculated** native-to-processed rate is 26.667 kHz → 10 kHz, with a 4.5 kHz filter pass edge, 5 kHz Nyquist and approximately 2.53 ms FIR group delay. Standard Welch uses 4096 samples, a periodic Hann window and 50% overlap. Its bins are 2.44 Hz apart. Each segment belongs to the window in which it ends, so adjacent window scores can share input. The full capture computes spectra. The monitoring capture used here disables spectra and has only STATS plus event snippets. [Node concept](../firmware/sensorknoten-konzept.md#4-signal-chain-26667-khz-to-10-khz) · [Python reference](../../scripts/window_stats.py) · [Processing code](../../main/processing.cpp)

- **Measured replay conventions.** The existing parser verifies the full XYZ sessions including framing and CRC. A research adapter accepts the later provisional EVENT kind and checks its association with a confirmed start. Raw replays use the stored resampler coefficients and nominal sample-index time. Fixed-window comparisons reuse `events.band_stats` at q=.99 and k=3. They score every raw threshold decision and merge neighbouring alarms into episodes for the metrics. The separate scalar drift replay models Stage A learning, recomputation and hold. It agrees with the existing reference on a focused cross-check.
- **Calibration.** Local fixed comparisons omit the initial window and use the first 30 usable windows, or the first 59 for taps. Added scores have a zero floor in the prototype. The external bearing thresholds are relative to each rig's healthy run and omit the first and last windows for edge effects. The same 1 s CITEF and CWRU features are computed after rate conversion to a nominal node input and replay through the project FIR. The external data use native amplitude units and one channel per rig. There is no emulated clipping, sensor noise or mount transfer. The number of training windows is much smaller than a production calibration.
- **Counting.** Hit rate is hit intervals per labelled interval, hit records per fault record or flagged fault windows per evaluated fault window, as indicated. Latency uses the first scored window/chunk end and is relative to the replay marker. Bearing rig records contain the fault from the start. Their result is the time to the first flag in a file, so it cannot measure advance warning. Quiet rates use merged alarm episodes per evaluation hour. An alarm gap of more than 2 s starts a new episode in the XYZ/rig comparison. Duration follows the nominal window clock. Extrapolated rates from seconds of negative exposure have high uncertainty.
- **Ground truth.** Tap and provisional markers come from the firmware and are proxies for externally applied impacts. Match intervals run from 0.1 s before to 1.5 s after a marked start. Unmatched episodes are outside these intervals. The noise capture has deliberately low thresholds and no independent fault truth. Rail-VIVID has surveyed sites and its own spatial matching convention. These sources support comparisons on the given examples. Field recall, false alarms and end-to-end notification latency still need measurement.

### Local captures

**Measured**, unless a rate is derived from counts and exposure. Entries in the detector columns show hits over marked impacts, then unmatched episodes. A dash indicates missing coverage. The Mahalanobis column uses the time features and four Welch bands per axis.

| Capture | Complete 1 s windows | Recorded events | Fixed Stage A window | Stage A 100 ms peak | Welch bands | Mahalanobis |
| --- | ---: | ---: | --- | --- | --- | --- |
| `stage3-quiet60-20261204.xyz` | 60 | 0 | 0 episodes | 0 episodes | 0 episodes | 3 episodes |
| `stage3-tap-20261204.xyz` | 300 | 10 | 9/10 · 3 | 9/10 · 1 | 10/10 · 7 | 10/10 · 8 |
| `v2a-quiet-70min.xyz` | 4216 | 0 | 0 episodes | — | — | — |
| `prov-quiet-default-120min.xyz` | 7228 | 2 | 2/2 · 0 | — | — | — |
| `prov-noise-150s.xyz` | 150 | 26 | 0 flagged windows | 0 flagged chunks | 11 flagged windows | 96 flagged windows |

On taps, the **calculated** unmatched-episode rates over 224 s of unmarked nominal exposure are 48.2/h for Stage A windows, 16.1/h for the fast peak, 112.5/h for Welch and 128.6/h for Mahalanobis. The **measured** detections were 0.1–1.0 s, 0.1 s, 0–1.2 s and 0–1.0 s respectively relative to recorded start after removing the 0.1 s matching allowance. The fast-path replay scores after its chunk completes. The recorded starts mark the old detector's chunk, not the moment of contact, so they do not give the latency from contact to the ESP. The long quiet Stage A recording passed the original `events.py check` with all 4216 band groups matched, zero events and zero ambiguous decisions. [Reference replay](../../scripts/events.py) · [Benchmark](../../scripts/research/replay.py)

### Induced faults on real bearing rigs

**Measured** on these held-out records. Each cell shows flagged windows over evaluated fault windows. All methods flagged at least one window in each of the two CITEF fault runs and all three CWRU fault runs. First flags in those runs came at the end of window 2, the first scored window. There is no basis to rank the methods by lead time from these pre-seeded records.

| Method | CITEF small F1 | CITEF large F4 | CITEF held-out healthy, 28 s | CWRU inner / ball / outer | CWRU healthy at 1 HP, 8 s |
| --- | ---: | ---: | --- | --- | --- |
| Stage A-like time band | 4/28 | 2/28 | 1 episode (129/h) | 3/3 · 3/3 · 3/3 | 1 episode (450/h) |
| Welch carrier energy | 28/28 | 28/28 | 0 episodes | 3/3 · 3/3 · 3/3 | 0 episodes |
| Rectified broadband envelope | 28/28 | 28/28 | 0 episodes | 3/3 · 3/3 · 3/3 | 0 episodes |
| Hilbert broadband envelope | 28/28 | 28/28 | 0 episodes | 3/3 · 3/3 · 3/3 | 0 episodes |
| Rectified envelope at component bands | 28/28 | 28/28 | 0 episodes | 3/3 · 3/3 · 3/3 | 0 episodes |

CITEF separates two repeats of the same healthy condition at 500 rpm. The tested 1.8–4.0 kHz carrier is a subset of the paper's 1.8–6.1 kHz band. The component score looks near 45 Hz and its second harmonic. The authors report the rolling-element frequency at 45.03 Hz. CWRU runs use the drive-end channel with 0 HP training and fault files and a 1 HP healthy file. The paper-supported component orders and the 1797 rpm condition imply approximately 107, 141 and 162 Hz. The normal calibration has only 3 interior windows, and each seeded fault test has 3 evaluated windows. The CWRU result is a sensitivity check under a load mismatch. [CITEF data and paper](https://zenodo.org/records/3898942) · [CITEF frequency analysis](https://www.mdpi.com/1424-8220/20/12/3493) · [CWRU fault frequencies](https://engineering.case.edu/bearingdatacenter/bearing-information)

### Semi-synthetic narrowband fault, wheel impacts and state changes

The raw trials add deterministic acceleration to the native X counts on the measured 60 s quiet recording **before** the project FIR. Each trial uses the same 30 clean calibration windows and shares the same noise background. Results are **measured in replay**.

![On CITEF's bearing rig, the carrier band flags 56 of 56 fault windows compared with 6 for the time band. On the strongest injected modulation Welch flags at 2 seconds, both envelopes at 3 and Stage A at 18.](figures/bearing-detection.svg)

The **proposed test input** uses a 2700 Hz carrier and 105 Hz modulation at 60% depth, with a 27 s amplitude ramp. Rows show **measured** seconds from ramp onset. A dash means no flag by the end of observation. The 2680–2720 Hz score uses prior knowledge of the injected carrier. Field resonance selection needs independent calibration.

| Final carrier amplitude (m/s²) | Stage A window | Stage A fast peak | Welch 2400–3200 Hz | Welch 2680–2720 Hz | Rectified 102–108 Hz | Hilbert 102–108 Hz |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.002 | — | — | — | — | — | — |
| 0.005 | — | — | — | 25 | — | — |
| 0.012 | — | — | 23 | 16 | 25 | 25 |
| 0.030 | — | — | 9 | 7 | 12 | 16 |
| 0.180 | 18 | — | 2 | 2 | 3 | 3 |

At the strongest setting, the **calculated** lead over Stage A was 16 s for Welch and 15 s for both envelope paths. At 0.005–0.030 m/s², Stage A never fired and there is no measured finite lead against it. The zero-injection control had zero episodes from all five scores and the fast peak over 29 s. Clean exposure in each injected trial is only 1 s. The separate control is the quiet reference for that comparison. Every method's threshold was fit with the same robust rule on its own noise distribution and floor, so each method is compared at its own noise threshold.

The **proposed impact input** rings at 1150 Hz once per turn, with phase sweeping approximately 8–20 turns/s. At 0.09 m/s² the **measured** hit counts were 0/3 for Stage A, 2/3 for Welch carrier energy (4 and 5 s) and 3/3 for synchronous 1× demodulation of the rectified carrier (1 s each). None gave an unmatched episode during 10 s of unlabelled exposure. At 0.18 m/s² both spectral approaches detected 3/3 at 1 s, and Stage A detected 0/3. At 0.35 m/s² the Stage A window also detected 3/3 at 1 s, Welch had two additional episodes and order tracking had zero. The fast peak did not detect any of these small injected pulses. Angular phase in this experiment is exact. A field system needs measured phase or a speed-derived phase with uncertainty.

Normal-state changes were **measured in a feature-domain replay** over the 70 min quiet recording. Every 90 s the scenario switches between unscaled quiet windows and 4× RMS/peak on all axes. Kurtosis is held at its measured value because uniform scaling preserves it. A second replay adds +8% X RMS to four 30 s intervals within the high state. Each state has 90 calibration windows.

| Fixed reference | Unmatched episodes on healthy changes (4036 s) | Hits on small high-state faults | Unmatched episodes with injected faults (3916 s) |
| --- | ---: | --- | ---: |
| Idle reference applied everywhere | 22 (19.62/h) | 4/4 while already flagging the high state | 26 (23.90/h) |
| Pooled idle and high state | 0 (0/h) | 0/4 | 0 (0/h) |
| One reference per supplied state | 5 (4.46/h) | 4/4, after 1 s each | 5 (4.60/h) |

Train each state through repeated healthy transitions, use entry/exit hysteresis on speed and load, and apply a transition state or a bounded grace period. Record the original transition while suspending state training during it. A new or stale context state should preserve the fast alarm and collect diagnostic evidence with low confidence.

### Slow drift and adaptation

**Measured in semi-synthetic replay.** X-axis RMS reference center was 0.049406 m/s² on the measured 70 min run. The first 2400 windows supplied reference statistics, the next 1200 supplied trend calibration and all 3600 seeded the Stage A bands. The remaining 616 s were scored once for quiet alarms and tiled separately as the three-hour carrier. The added slope is linear and expressed as a percentage of the initial reference per hour. The +25% boundary defines a repeatable test point.

![EWMA warns after 89, 70 and 39 seconds. The adaptive center absorbs about 99–100%, 97% and 83% over one-, ten- and sixty-minute horizons.](figures/drift-warning.svg)

| Detector | Delay at +10 / +25 / +100% per h (s) | Lead to +25% at those rates (s) | Quiet starts in 616 s |
| --- | --- | --- | ---: |
| Fixed Stage A, 0.1 m/s² floor | — / — / 3666 | — / — / −2766 | 0 |
| Fixed Stage A, floor removed | 766 / 310 / 73 | 8234 / 3290 / 827 | 0 |
| Continuous Stage A, default floor, all tested horizons | — / — / — | — / — / — | 0 |
| Fixed-reference EWMA, 60 s half-life | 89 / 70 / 39 | 8911 / 3530 / 861 | 0 |
| Fixed-reference CUSUM | 73 / 44 / 32 | 8927 / 3556 / 868 | 2 (11.69/h) |
| Page–Hinkley, with running mean | 73 / 44 / 32 | 8927 / 3556 / 868 | 1 (5.84/h) |
| Mann–Kendall ordinal score | 300 / 300 / 300 | 8700 / 3300 / 600 | 0 |

At the default floor, the continuous model absorbed **99.0–99.6%, 97.2–97.3% and 83.2–83.4%** of final injected growth in its center for 60, 600 and 3600 accepted-window horizons, respectively, across the three rates. With the floor removed, continuous mode still missed every combination except +100%/h at the 3600-window horizon. That combination triggered at 73 s before the center could follow. The fixed floor is approximately double the quiet RMS. This explains the fixed band's slow response, and it can hide how the adaptation behaves. Tests use an upper-only RMS model with Stage A cadence and threshold math. Other channels or events can hold the learned band longer in service.

**Calculated** for an ideal steady linear ramp with every window accepted, q=.99, k=3 and a filled horizon of H seconds at 1 Hz. For slope r, the center lags by rH/2, the 99th percentile by approximately 0.01rH and the MAD is approximately rH/4. The trigger therefore stays about **0.732rH above** the current value and the release line about 0.546rH above it. This identity approximates a fully populated 24 h horizon too. The 24 h startup, noise, exclusions and adoption dynamics were outside the three-hour sweep. [Stage A specification](../firmware/baseline-v2-design.md#4-definitions) · [Drift prototype](../../scripts/research/trends.py)

Run EWMA in a frozen reference channel for each healthy operating state. CUSUM is attractive when an actionable shift size is known. Page–Hinkley's moving mean is a useful change-point comparator and can follow sufficiently slow drift. For Mann–Kendall, the prototype ranks 12 one-minute block medians using an ordinal score. Significance with serially correlated observations needs modified variance or block resampling. With illustrative limits and 616 s of quiet time, zero observed alerts gives weak evidence about the production rate. [NIST EWMA](https://www.itl.nist.gov/div898/handbook/pmc/section3/pmc324.htm) · [NIST CUSUM](https://itl.nist.gov/div898/handbook/pmc/section3/pmc323.htm) · [Page, continuous inspection](https://doi.org/10.1093/biomet/41.1-2.100) · [Hamed and Rao](https://doi.org/10.1016/S0022-1694(97)00125-X)

### Measured track-position replay

Rail-VIVID is a controlled field dataset with surveyed joints and switch features. The benchmark uses its front axlebox vertical channel from `AtoB_20_2` for calibration and `AtoB_20_3` for evaluation. At **literature** 2 kHz with source low-pass at 500 Hz, the comparison covers low-frequency track impact energy. Interpolation gives the project's spectral grid. The **measured** 288 s calibration contains 230 usable off-site windows after guarding overlapping Welch segments. The separate 245 s evaluation covers nine surveyed sites. Each site and candidate episode matches at most once within a proposed 12.5 m radius.

![Rail-VIVID site coverage and unmatched alarm rate for three threshold settings, over one 245-second held-out pass.](figures/rail-vivid-tradeoff.svg)

| q / k | Time features, sites hit | Time unmatched/h | Welch, sites hit | Welch unmatched/h |
| --- | ---: | ---: | ---: | ---: |
| .99 / 3 | 0/9 | 0 | 0/9 | 0 |
| .975 / 1 | 6/9 | 1058.0 | 2/9 | 29.4 |
| .95 / 0 | 9/9 | 1234.3 | 7/9 | 308.6 |

At q=.95, offsets to nearest GPS passage time were **measured** at −0.158 to +2.368 s for time features and −1.333 to +1.159 s for Welch. GPS location uncertainty and episode-start assignment influence those offsets. Unmatched counts include potential unlabelled track effects and duplicate alarms. Confirm by chainage across passes or wheelsets and fit limits against surveyed track, including sections known to be clear. [Dataset](https://huggingface.co/datasets/saluslab/Rail-VIVID) · [Study and site coordinates](https://pmc.ncbi.nlm.nih.gov/articles/PMC13601582/#T2) · [Spatial replay](../../scripts/research/rail_vivid.py)

## Detector comparison

Time and memory below are **calculated estimates** unless identified as measured. Values refer to added CPU per 1 s window at 240 MHz. PSRAM access, Wi-Fi and scheduling can increase wall-clock latency.

| Candidate | Performance and intended use | ESP32-S3 time and state | Explanation and setup |
| --- | --- | --- | --- |
| **Welch band energy** | CITEF 56/56 versus 6/56 Stage A. Track coverage depends strongly on threshold. Use on axleboxes and stationary bearing housings. | 0.26–1.02 ms if Welch exists, based on 6147 bin visits × 10–40 cycles/bin. Under 1 KiB of coefficients and accumulators. Enabling the full spectrum on monitoring adds its **measured** 58 ms/window first. | Simple per-band RMS. Select bands per mount and state. Reuse power sums or benchmark sparse filters if spectrum is off. |
| **Rectification and envelope spectrum** | Same CITEF detection and 3 s warning in the stronger injected case. Needs an excited resonance and clean carrier. | About 3–6 ms/window/axis. Four biquads at 0.714 ms each per 10,000 samples plus a 1024-point transform at 0.269 ms gives 3.13 ms kernel-only. About 8–16 KiB shared work buffers plus twiddles. | Clear carrier and fault-order evidence. Moderate setup because the carrier changes with mount and speed. Start on gateway, then consider one axis on node. |
| **Hilbert and spectral kurtosis** | Hilbert matched rectification on the small rig tests. Spectral kurtosis and the kurtogram are literature candidates for carrier selection. Track shocks and switched loads can also be impulsive. | Hilbert about 15–25 ms/window/axis with overlapping 4096-point complex transforms. About 32 KiB complex scratch plus twiddles and overlap. Multiband kurtogram cost grows with filters and levels. | Fit on independently labelled runs. Confirm repeatability, harmonics and sidebands. Gateway first. |
| **Order tracking** | With true synthetic phase 3/3 at weak impact setting, 1 s each. Rail wheel phase and bearing orders. Machines at VFD speeds, 1×/2×/blade-pass. Tacholess remains an unmeasured candidate. | A phase accumulator on a decimated 1 kHz envelope and 1–3 orders costs roughly 0.2–2 ms at 50–150 cycles per sample per order. Under 1 KiB excluding carrier and angle source. Long order spectra add buffers. | Explain in orders and source confidence. Tune encoder, speed and wheel diameter or drive ratio. Gateway first. |
| **State-specific band** | 4/4 injected high-state RMS shifts at 1 s, 4.46/h on healthy changes versus 19.62/h for an idle-only baseline. Use for both rail speed/traction and machine idle/load/product. | Comparison and state lookup below 0.1 ms for tens of channels in cache. Fitting depends on history. Separate full rings dominate memory. | Prefer ECU/PLC setpoints or measured state. Fit representative transitions, dwell times and an unknown state. |
| **EWMA, CUSUM and Page–Hinkley** | In one drift sweep, EWMA gave zero quiet alerts and 39–89 s delays. CUSUM and Page–Hinkley were earlier and raised quiet alerts. Useful on both applications after state selection. | Estimate below 0.05 ms across a few dozen channels with tens of operations per feature. Tens of bytes per feature including current score, reference and counters. | Show signed deviation, persistence and state. Calibrate half-life or allowance and limits. EWMA is a good on-node health notice after reference validation. |
| **Mann–Kendall** | 300 s in this sweep. Gateway check for days of noisy health scores and irregular maintenance schedules. | The prototype over 12 medians needs 66 pair comparisons per update, below 0.1 ms at this scale. About 300 B/channel for one minute of float samples plus block medians. Longer histories grow with window count. | Show slope and change dates alongside the rank statistic. Account for autocorrelation and missing context. |
| **Shrinkage Mahalanobis** | 10/10 tap markers but 3 unmatched quiet episodes in 29 s. Revisit per state for rail and machines. | 0.02–0.08 ms for p=21 and 10–40 cycles per quadratic term, around 1.9 KiB of mean/matrix per state plus scales. Fit off-device. | Correlations can help. Report contributing features and empirical limits. Validate against changing mount, load and season. |
| **Isolation Forest / One-Class SVM** | Unmeasured here. Compare with per-state band and Mahalanobis on whole held-out machines, stages and seasons. Novel healthy states can look anomalous. | Example 64-tree forest at depth 8 uses about 512 comparisons and roughly 0.04–0.22 ms at 20–100 cycles per step. Model size depends on node count. RBF SVM scales as support vectors × features plus exponentials. With 100 × 21 float inputs, vectors alone occupy 8.2 KiB. | Higher calibration burden and weaker direct explanations. Keep both on gateway. |
| **TinyML reconstruction** | Unmeasured here. An autoencoder can score feature interactions. Drift and novel healthy states affect it like other learned models. | Example 21→8→3→8→21 has 384 integer MACs and 384 raw int8 weights before biases/scales. Rough arithmetic estimate 0.016–0.080 ms at 10–50 cycles per MAC. Runtime, tensor arena and preprocessing need measurements. | Choose LiteRT Micro or ESP-DL after a model beats the simpler benchmark on held-out units. Log feature residuals. |
| **Fault-class hypotheses** | Unmeasured here. Use the signatures below. Bench recordings lack independent labels for a classification test. | Thresholding a dozen ready feature scores costs below 0.1 ms. Feature generation dominates. | Provide evidence and an unknown or ambiguous outcome. Validate on gateway. |
| **Rail hunting and track position** | Hunting is literature-only in this study. Track matched at most 9/9 on one pass, with impractical unmatched rates at permissive limits. | A pair of biquads at 200 Hz is roughly 0.03 ms kernel-only/axis following a separate anti-alias decimator. Local axis history can be under 16 KiB at 200 Hz for 20 s of float data. | Fit bogie axes and speed gate with vehicle engineering. Match route geometry and passes on gateway. |

The **measured input budget supplied with the brief** was 22.4% core 1, 58 ms spectrum and 29 ms monitor per window, with 184 KB internal heap and 3.1 MB PSRAM free. Earlier project measurements show about 12 ms remaining FIFO headroom after a timed wake and about 3.6 ms for the heaviest observed block. Total CPU per second is a different constraint from worst uninterrupted time per block. Slice fast work by axis and DMA block. Benchmark FIFO service delay, busiest block, allocation high water and p99 latency under concurrent Wi-Fi and replay. [Project profiling](../firmware/ressourcen-und-optimierung.md#3-latency) · [ESP-DSP cycle measurements](https://docs.espressif.com/projects/esp-dsp/en/latest/esp32/esp-dsp-benchmarks.html)

The **calculated** history cost for the actual Stage A float ring is 86,400 × 4 bytes, **337.5 KiB per feature**. The design note proposes f16, which would take 168.75 KiB per feature and needs numerical validation. Three axes × four new bands in float consume approximately **3.96 MiB**, above the stated free PSRAM before Wi-Fi and buffering. Five full nine-channel state rings would consume approximately 14.8 MiB. Share and bound history across states, use decimated summaries or fit and store compact reference parameters on the gateway. [Stage A storage](../../main/monitor.cpp) · [Design memory plan](../firmware/baseline-v2-design.md#10-bandwidth-and-memory)

### Feature and hypothesis design

- **Bands.** On stationary machinery, use shaft orders for unbalance, alignment and vane/blade passing where speeds and counts are available. Choose resonance carriers for bearing envelopes at each mounting point. The 10–100, 100–500, 500–1800 and 1800–4000 Hz bands in this prototype are broad research features. For rail, separate low-frequency carbody and bogie motion from wheel/rail shock bands. A published full-scale flat test reports 100–500 Hz, around 1.3 kHz and around 4.8 kHz in its configuration. The last is close to this processing chain's transition. A few diagnostic bands plus an explicitly sized narrow line score keep history bounded. [Bearing diagnosis tutorial](https://doi.org/10.1016/j.ymssp.2010.07.017) · [Wheel-flat rig](https://www.emerald.com/rs/article/1/1/76/335780/Experimental-study-of-the-wheel-rail-impact-caused) · [Pump vibration analysis](https://vi-institute.org/publications/pump-vibrations-part-2-analysis/)
- **Envelope band choice.** On a separate calibration run, compare candidate band signal-to-background around BPFI, BPFO, ball/roller spin and cage frequencies and their harmonics or sidebands. Geometry and relative race speed determine these frequencies. An offline kurtogram can propose a resonance band. Check event recurrence to distinguish isolated shocks. The causal rectifier passes absolute bandpass output through a 400 Hz low-pass before decimating to 1 kHz. The prototype's fourth-order Butterworth attenuation is **calculated** at 8.5 dB at the new 500 Hz Nyquist frequency and 17.3 dB at 650 Hz, which folds to 350 Hz. Validate alias rejection or tighten the filter during the pilot. The Hilbert comparator uses one offline window at a time and includes edge effects. [Fast kurtogram](https://doi.org/10.1016/j.ymssp.2005.12.002) · [Locomotive envelope study](https://www.mdpi.com/1424-8220/18/12/4344)
- **State and speed.** Use verified axle speed, brake/traction and mode for rail, and RPM/load/product/flow for stationary equipment. GNSS speed can supply a degraded estimate in the open, with freshness and wheel slip accounted for. If context is missing, track a stable harmonic family with a confidence score before assigning an order. Vibration-level clustering is exploratory and should freeze during suspected faults to prevent a fault becoming a new healthy state. For cyclic load, track phase with a cycle-start signal or a running phase estimator and use fixed references for amplitude and residuals. The TODO documents why freezing free-running phase causes false notices. [Computed order tracking](https://doi.org/10.1006/mssp.1996.0056) · [Tacholess tracking review](https://doi.org/10.1109/TIM.2019.2902806) · [Load-cycle TODO](../../TODO.md)
- **Class evidence.** High peak and impulsive energy across bands suggest a shock. Repeated carrier bursts at bearing frequencies suggest a rolling bearing. Sustained radial 1× with phase consistency suggests unbalance in a stationary machine. Repeated impacts at wheel phase suggest a wheel defect. Narrow lateral bogie oscillation with speed and multi-sensor persistence suggests hunting. Recurrence at the same chainage across otherwise independent passes suggests a track source. Store score, matched feature, axis, speed confidence, event time and alternative hypotheses. Validate whole bearing, vehicle, route and asset hold-outs before reporting class precision or recall. [Leakage in bearing classification](https://doi.org/10.1109/ACCESS.2024.3497716) · [Rail hunting case study](https://www.mdpi.com/1424-8220/24/12/4027)

## Accelerometer-only operation

This mode uses the three axes of the node's accelerometer. All measurements and decisions can run locally without GPS, a tachometer, vehicle or plant bus inputs, or a gateway. Its practical target is to detect changes and preserve useful evidence for a maintenance check. Stationary machinery running in a repeatable pattern is a good starting point. On a train, wheel, track and drivetrain vibration can reach the same sensor, so cause assignment is more conditional.

| What the node can report | Evidence available from acceleration alone |
| --- | --- |
| **Strong impact** | Detect a short peak and retain the time, axis and raw snippet. Flag clipping when samples reach the measurement range. |
| **Persistent change** | Compare selected frequency bands and a smoothed trend with an approved healthy reference. Compare like-looking vibration patterns and suspend reference learning during alarms or unfamiliar patterns. |
| **Possible bearing or wheel fault** | An envelope or repetition score can reveal short bursts that recur. A strong pattern makes a targeted inspection reasonable. If different sources could explain the same vibration, report the observed pattern and leave the cause open. |
| **Estimated rotation rate** | Track a stable frequency and its multiples when they are consistent with one rotating part. If the estimate is weak, absent or ambiguous, retain the impact and trend checks and report rotation as unknown. An independent speed, absolute location and track identity remain unavailable in this mode. |

**What the replay demonstrated.** The CITEF carrier band flagged 56/56 fault windows with acceleration as its only detector input, at one fixed rig operating point. In the synthetic wheel-impact replay, the order detector received the exact injected wheel phase. Sensitivity with rotation estimated from the accelerometer remains unmeasured on this node. Published studies have extracted rotation cues from bearing vibration and from axlebox acceleration under their test conditions. Weak or competing frequency patterns can leave the estimate ambiguous. [CITEF results](#induced-faults-on-real-bearing-rigs) · [Impact replay](#semi-synthetic-narrowband-fault-wheel-impacts-and-state-changes) · [Bearing analysis without a tachometer](https://www.mdpi.com/1424-8220/13/8/10856) · [Axlebox wheel-flat study](https://doi.org/10.1093/tse/tdaf060)

**Proposed on-node sequence.** Keep the fast peak path and add a few mount-specific frequency bands and a fixed-reference EWMA. Then test recurrence over several windows and use an estimated rotation rate only when the pattern stays consistent. A useful maintenance message would be *“Short, regularly spaced impacts are increasing. Check the bearing and its mounting.”* Test on a stationary machine across startup, steady operation and load changes, and on an axlebox over varied track and speed. Score impact recall, unmatched events, trend warning time and how often the rotation estimate is available and correct. Independent speed and inspection records can be used as test references while the detector itself receives only acceleration.

## Railway installation and signals

The reported ranges below come from **literature**. The g equivalents use **calculated** standard gravity conversions. Three mounting locations see different mechanical transmission paths and diagnoses.

![HS2 measurement ranges of approximately ±1 g at the carbody, ±5.1 g on the bogie and ±102 g on the axlebox. Both published wheel-flat rig peaks are above the IIS3DWB ±16 g limit.](figures/rail-measurement-ranges.svg)

| Location | Typical monitoring question | Published range example | Assessment for the IIS3DWB |
| --- | --- | --- | --- |
| Carbody | Ride comfort, pitch/roll and local installation vibration | HS2 specifies triaxial ±10 m/s², DC–250 Hz at both carbody ends. A metro study installed floor sensors rated ±5 g. | Plausible with low range for resolution and headroom for service shocks. Check orientation, DC/gravity treatment, mounting and the comfort weighting separately. |
| Bogie | Lateral hunting, suspension behaviour and transmitted track shocks | HS2 specifies ±50 m/s², DC–250 Hz for specified vertical/lateral locations. The metro study installed ±18 g sensors and observed about 5 Hz hunting. | Nominal full scale and passband cover the cited HS2 numbers. Verify mounted accuracy, low-frequency noise, service peaks and qualification for the vehicle. Use longer windows and a lateral channel. |
| Axlebox | Rolling bearings, wheel flats, corrugation, joints and crossings | HS2 specifies vertical ±1000 m/s², DC–500 Hz. The metro study installed ±100 g. A full-scale rig recorded peak 913 m/s² near 35 km/h (93.1 g) and 233 m/s² at 250 km/h (23.8 g). | ±16 g can clip axlebox shocks. The sensor's 6 kHz analog/mechanical signal bandwidth and the project's 4.5 kHz effective pass edge cover different ranges. Use a high-range reference and compare resolution, clipping and mounted response. |

[HS2 technical specification p. 172](https://www.gov.uk/government/uploads/system/uploads/attachment_data/file/730116/HS2-HS2-RR-SPE-000-000007_P07_Train_Technical_Specification.pdf#page=173) · [Metro measurements, Table 1 and §3.2](https://www.mdpi.com/1424-8220/24/12/4027) · [Full-scale wheel-flat rig](https://www.emerald.com/rs/article/1/1/76/335780/Experimental-study-of-the-wheel-rail-impact-caused) · [Local IIS3DWB datasheet](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=1)

Reference sensor options include a **literature** ADXL1004 (±500 g and DC–24 kHz typical at −3 dB, with external ADC and antialias filter) or a PCB 352C04 IEPE device (±500 g peak and 0.5–10 kHz at ±5%, with a conditioner and DAQ). These examples offer range for the cited shocks. Run a parallel comparison with the low-noise IIS3DWB for weak bearing signals at the same validated mounting point. Record overloads, temperature, contact stiffness and mounted passband. [ADXL1004 datasheet p. 3](https://www.analog.com/media/en/technical-documentation/data-sheets/adxl1004.pdf#page=3) · [PCB 352C04](https://www.pcb.com/products?m=352C04) · [Mounting guidance](https://www.pcb.com/resources/technical-information/tips-from-techs/mounting-techniques)

### Standards and thresholds

| Reference | What can be used here |
| --- | --- |
| EN IEC 61373:2026 | Equipment shock and vibration qualification. Use the specified vehicle mounting category in qualification planning. Edition 2026 supersedes the older European edition according to DIN. [IEC](https://webstore.iec.ch/en/publication/68999) · [DIN notices](https://www.din.de/resource/blob/1292464/5c8483b447ba772adf43c57a5f65148a/2026-11-bildschirmversion-data.pdf#page=154) |
| EN 14363:2016+A1+A2 | Running-characteristics assessment. The published review's Table 1 gives the simplified bogie-frame lateral stability assessment as a band around the dominant oscillation (±2 Hz), RMS over 100 m with a maximum 10 m step, and an RMS limit of (12 − M/5)/2 m/s² for bogie mass M in tonnes. Treat these **literature** values as an assessment reference for the cited case. Obtain the applicable licensed edition and agree whether its method and limit apply to the vehicle before specifying an operational threshold. [DIN listing](https://www.dinmedia.de/de/norm/din-en-14363/357433644) · [Review §2.2 and Table 1](https://www.mdpi.com/1424-8220/24/17/5719) |
| EN 15827:2025 and UIC 515 | EN 15827 covers running-gear engineering, design, validation and maintenance. UIC 515-0/-1 covers passenger trailer bogies and their components. Use the applicable documents for installation and vehicle engineering. [EN 15827](https://uat-ecommerce.sist.si/catalog/standards/cen/c8227242-b22c-4429-afe7-8318029ed75d/en-15827-2025) · [UIC 515-0](https://shop.uic.org/en/51-running-and-suspension-gear/962-passenger-rolling-stock-trailer-bogies-running-gear.html) · [UIC 515-1](https://shop.uic.org/en/51-running-and-suspension-gear/968-passenger-rolling-stock-trailer-bogies-running-gear-general-provisions-applicable-to-the-components-of-trailers-bogies.html) |
| ISO 20816 | Apply the correct part and mounting/operating class to stationary machine vibration severity. Part 3:2026 covers specified industrial machines under steady operation including some fans/conveyors, with gear and bearing fault diagnosis outside scope. Use the relevant pump part or ISO 10816-7 as applicable. A velocity severity channel needs a defined band and calibrated acceleration integration. [ISO 20816-3:2026](https://www.iso.org/standard/89922.html) · [ISO 10816-7](https://www.iso.org/standard/41726.html) · [ISO 20816-7 project](https://www.iso.org/standard/92744.html) |

### Wheel flat, hunting and track impact

![A wheel flat produces pulses at the same wheel angle on successive revolutions. A track feature produces pulses at the same track position on successive passes.](figures/wheel-phase-and-track-position.svg)

- **Wheel flat.** Pair each broadband axlebox impact with wheel angle. Accumulate recurrence and harmonic agreement across several rotations as speed changes. Compare opposite sides and nearby axleboxes. **Calculated example** for 0.84 m wheel diameter without slip, 100 km/h means 10.53 Hz and six turns take 0.57 s. The expected rate changes with wheel wear, speed and slip. Use actual axle rotation where available. [Wheel-flat experiment](https://www.emerald.com/rs/article/1/1/76/335780/Experimental-study-of-the-wheel-rail-impact-caused)
- **Hunting.** Use signed lateral bogie acceleration, a low-frequency filter or longer spectrum, a speed gate, coherent oscillation on adjacent sensors and persistence over distance. Start with a **proposed** exploratory band around 0.5–10 Hz and adjust on the vehicle. Existing 2.44 Hz Welch bins are too wide near the low end. A 100 m gate takes a **calculated** 3.6 s at 100 km/h, which is an evidence-collection latency distinct from delivery. Have vehicle dynamics specialists select the operating threshold and validation cases. [Field study](https://www.mdpi.com/1424-8220/24/12/4027)
- **Track impacts and alignment.** Associate vertical/lateral evidence with track, chainage, direction, time and position quality. Match across wheelsets using axle spacing and across independent passes. Flag groups near switches separately. A measured acceleration event is an indicator of a possible track contribution. Track geometry requires a separate measurement/assessment method. Use odometry and a digital track map through GNSS gaps and represent ambiguous track assignments explicitly. [Track geometry scope](https://www.dinmedia.de/en/standard/din-en-13848-1/294080623) · [CLUG localisation](https://digitale-schiene-deutschland.de/en/projects/CLUG)

## Node and CAN Edge

The project plan uses CAN Edge as the Pi-side application. Its existing proposed node data connection is read-only. Merge authorized vehicle-bus and TCMS fields at the gateway using the agreed signal dictionary, units and timebase. For stationary plants, the analogous feed is the PLC or drive. Start with axle/vehicle speed, rotation quality or encoder count, wheel diameter/version, braking, traction, slip, direction and door state. Add position/track identity and confidence, and load or temperature when it shifts the baseline. For fixed plant, use RPM, pump flow/pressure, motor load and commanded recipe where relevant. [Gateway plan](../superpowers/plans/2026-12-04-sensor-node-latency-and-can-edge.md#b-first-gateway-slice-from-a-recording) · [Node gateway concept](../firmware/sensorknoten-konzept.md#10-gateway-side-can-edge)

| Place | Responsibilities |
| --- | --- |
| **Node** | Continuous acquisition, capture quality/clipping, the existing peak path, provisional/confirmed event identity, pre/post raw data and small state-independent features. Run a fixed-reference EWMA locally when reference provenance, context and recovered configuration are reliable. Give event metadata higher queue priority than spectrum/raw. |
| **Gateway** | Associate context by sample time and monitor age/quality. Store full health history, fit models and manage reference versions. Compare order scores, reason across nodes and locations, deduplicate and hand off notifications. Replay diagnosis at historical sample time so late frames do not distort live trends. |
| **Cloud or central storage** | Longitudinal comparison, maintenance labels, fleet performance and research model training. The local trigger and evidence queue operate through a disconnection. |

Use the capture event's acquisition sample index and a stream-specific monotonic/UTC time anchor. Give each context value a time, source, validity and age. If live speed is needed on-node, specify a separate versioned context input via the Pi, with a TTL and an unknown-state fallback. A **calculated** 10 ms timestamp error at 250 km/h moves a track match by about 0.69 m.

The current 26 s PSRAM event ring is an acquisition buffer. Add a bounded replay queue that retains event metadata ahead of clips and low-priority spectra. Use stable device and session IDs, event ID and stream/index range for idempotent retry. Replay a bounded overlap, keep a deduplication checkpoint on the gateway and emit explicit gap records. Deleting a queued clip based on confirmed delivery would require a separately agreed acknowledgment protocol. Let live high-priority events pass a bounded backlog. **Calculated rates** at 10 kHz × 6 bytes are 60 kB/s per active raw clip. A 2 s pretrigger uses 120 kB. Thirty seconds of continuously active raw demand 1.8 MB per node before framing, live traffic and safety reserve. Compare this with the project's estimate of approximately 5.7 MiB per 30 s at the full laboratory stream (~195 KiB/s). Test outage recovery, slow clients and simultaneous clips before agreeing retention. If required outages exceed PSRAM or need power-loss survival, assess write endurance and use a durable queue at the first connected edge with enough storage. [Replay and scheduling plan](../superpowers/plans/2026-12-04-sensor-node-latency-and-can-edge.md#c-reduce-the-alarm-delay-and-bound-output-backlog)

## Recommended implementation order

1. **Stage B · adoption and notices.** Follow the design note's pending/adoption tests. Add a shadow replay overlay for a few per-mount Welch features and gateway context. Record which state, threshold and feature explained each start. Validate that sustained healthy changes produce a noticed adoption and that a transient or missing context cannot enter a healthy reference inadvertently.
2. **Stage C · fixed health and persistence.** The current design note assigns the fixed health reference to C, while the brief refers to it as B. Freeze a healthy per-state reference with explicit commissioning. Log EWMA and optionally CUSUM beside the defined ratios. Store reference version and health calibration metadata with NVS persistence. Test restart, adoption and offline delivery. The immutable reference and adaptive trigger band have separate purposes.
3. **Latency plan package C · deliver evidence.** Use the plan's provisional event IDs, next-frame priority, bounded send backlog, independent output cursors and explicit gap reporting. Run combined FIFO and queue stress with Wi-Fi active. Measure physical impulse-to-decision and Pi receipt under load, then confirm who owns operator notification.
4. **Application pilots.** Run rectified envelopes and speed-synchronous features on gateway for an axlebox and a representative stationary machine. Pair triggered clips with scheduled raw windows and speed context so the pilot also sees weak signals below the existing trigger. As a **calculated example**, a 4 s raw capture every 10 min is 240 kB per clip and 0.4 kB/s average per node before framing. Trial the vehicle-specific low-rate lateral screen and map-based track association. Move proven, resource-bounded features to node. Benchmark multivariate and class scoring against these simpler baselines on independent assets before giving them alarm authority.

[Baseline stages and acceptance](../firmware/baseline-v2-design.md#9-stages-and-acceptance) · [Latency plan and Pi measurement](../superpowers/plans/2026-12-04-sensor-node-latency-and-can-edge.md#e-measure-latency-and-scale-on-the-pi)

## Open measurements and decisions

- Which vehicles, bogie positions, wheelsets and operating states should set the acceleration range? Compare noise and overload with a calibrated reference, including curve, switch, braking and wheel-slide cases. Determine whether the full sensor band above the project's 4.5 kHz pass edge affects detection at those mounts.
- Which speed/rotation and vehicle context fields can CAN Edge read legally and reliably from the installed equipment? Measure timestamp accuracy, GNSS gaps, signal dropout and wheel wear or slip.
- Which failure classes and maintenance labels are available? Obtain healthy and fault runs, including full load and seasonal variation. Use held-out routes/vehicles and assets with shared false-alert targets before setting operator thresholds.
- Which EN 14363 assessment case, company procedures and tolerances govern the intended vehicle and alert? Obtain the valid edition and agree acceptance criteria with vehicle engineering.
- How much CPU and contiguous internal RAM remain during acquisition, simultaneous FFT, recomputation and Wi-Fi? Measure p95/p99/max latency, FIFO overruns, queue occupancy and recovery with a slow consumer. Agree per-device alert budget and acceptable data loss with the gateway owner.

## Data sources and reproduction

Local recordings stay in the original `docs/lokal/aufnahmen` directory. CITEF and OnboardEU were downloaded to `%TEMP%/codex-detection-research`. The CWRU and Rail-VIVID files used here are in `%TEMP%/codex-detection-data-a006ea7c1dff41c1b40c5d31ace4e56c`. Reproduction requires the sources below, the original project checkout's recordings, Python 3 and NumPy/SciPy. Measurements used Python 3.11, NumPy 2.4.6 and SciPy 1.17.1.

| Source | Rate and use | License and download |
| --- | --- | --- |
| UPM CITEF Bearing Database, Soto-Ocampo et al. | 40 kHz published and checked in MAT metadata. `Rod_1`, 30 s at 500 rpm for healthy repeats F0 R1/R2 and seeded F1/F4. Four MAT MD5s matched the publisher. | **CC BY 4.0**. Download `03_500_S1_RE_F0_R1.mat`, `06_500_S1_RE_F0_R2.mat`, `12_500_S1_RE_F1_R1.mat` and `42_500_S1_RE_F4_R2.mat` from [Zenodo](https://zenodo.org/records/3898942) into `%TEMP%/codex-detection-research`. [README p. 1](https://zenodo.org/records/3898942/files/READ_ME.pdf?download=1#page=1) |
| CWRU Bearing Data Center | 48 kHz drive-end fault and normal files used. Fault-table rate is published by CWRU and normal rate is documented by Smith and Randall. Seeded 0.007-inch defects at 0 HP. | Public research download with no explicit dataset license verified in the official pages. Local analysis only. Put `97.mat`, `98.mat`, `109.mat`, `122.mat` and `135.mat` in a directory outside the repository. [Normal](https://engineering.case.edu/bearingdatacenter/normal-baseline-data) · [Faults](https://engineering.case.edu/bearingdatacenter/48k-drive-end-bearing-fault-data) · [Smith and Randall](https://doi.org/10.1016/j.ymssp.2015.04.021) |
| Rail-VIVID, Salus Lab | 2 kHz physical train passes with 500 Hz source low-pass. Six vertical channels and GPS. Used channel 2 and two A→B passes. | **CC BY 4.0** for the data, separate from the paper terms. Download [AtoB_20_2.csv](https://huggingface.co/datasets/saluslab/Rail-VIVID/resolve/main/AtoB_20_2/AtoB_20_2.csv) and [AtoB_20_3.csv](https://huggingface.co/datasets/saluslab/Rail-VIVID/resolve/main/AtoB_20_3/AtoB_20_3.csv) outside the checkout. [Dataset](https://huggingface.co/datasets/saluslab/Rail-VIVID) |
| Paderborn University Bearing DataCenter | 64 kHz housing acceleration, four-second recordings, seeded and real damage. Sourcing comparison only. | **CC BY-NC 4.0**. Contact the source for commercial use. [University data and terms](https://mb.uni-paderborn.de/en/kat/research/bearing-datacenter) · [Test design p. 7](https://mb.uni-paderborn.de/fileadmin-mb/kat/PDF/Veroeffentlichungen/20160703_PHME16_CM_bearing.pdf#page=7) |
| IMS / NASA repository | Nominal 20 kHz and 20,480-point snapshots per acquisition in distributed README. Run-to-failure and intermittent snapshots. Sourcing comparison only. | NASA marks access public and cites U.S. government-works terms while crediting the University of Cincinnati IMS. Verify depositor terms before redistribution. [NASA IMS dataset](https://data.nasa.gov/dataset/ims-bearings) |
| FEMTO/PRONOSTIA | 25.6 kHz, 0.1 s acquisitions every 10 s. Suited to long trends. Sourcing comparison only. | Public download. The original data license was not verified. [NASA repository](https://www.nasa.gov/intelligent-systems-division/discovery-and-systems-health/pcoe/pcoe-data-set-repository/#toc-10-femto-bearing) · [PRONOSTIA paper p. 3](https://publiweb.femto-st.fr/tntnet/entries/1528/documents/author/data#page=3) |
| DLR/AIT OnboardEU | 4 kHz checked against timestamps in `Y617_3285050.h5`. In-service tram axlebox XYZ, position, speed and surveyed corrugation. Follow-up dataset with two passes inspected for suitability. | **CC BY 4.0**, file downloaded to `%TEMP%/codex-detection-research`. [Zenodo and terms](https://zenodo.org/records/16980643) |

No openly licensed raw field dataset with confirmed wheel flats or hunting labels was verified for replay here. CITEF provides induced rolling-element fault evidence on a small rig whose bearing was selected to have characteristics similar to railway axlebox bearings. Rail-VIVID provides measured track evidence. Use field measurements to cover the missing labels.

Run from the root of the research worktree, with Python and its two research dependencies installed in the active environment.

```text
python -m pip install numpy scipy
python -m unittest discover -s tests
python -m scripts.research.replay --captures PATH_TO_XYZ --citef PATH_TO_CITEF --cwru PATH_TO_CWRU --out PATH_OUTSIDE_REPO/detection-scores.json
python -m scripts.research.rail_vivid PATH_TO/AtoB_20_2.csv PATH_TO/AtoB_20_3.csv
python -m scripts.research.rail_vivid PATH_TO/AtoB_20_2.csv PATH_TO/AtoB_20_3.csv --quantile .975 --k 1
python -m scripts.research.rail_vivid PATH_TO/AtoB_20_2.csv PATH_TO/AtoB_20_3.csv --quantile .95 --k 0
```

### Additional method references

- Welch windowed spectrum and robustness to estimation variance. [Welch, 1967](https://doi.org/10.1109/TAU.1967.1161901)
- Covariance shrinkage, tree isolation and one-class novelty detection. [Ledoit and Wolf](https://doi.org/10.1016/S0047-259X(03)00096-4) · [Isolation Forest](https://doi.org/10.1109/ICDM.2008.17) · [One-Class SVM](https://doi.org/10.1162/089976601750264965)
- Microcontroller runtimes and model constraints. [LiteRT for Microcontrollers](https://developers.google.com/edge/litert/microcontrollers/overview) · [Espressif TFLite Micro](https://developer.espressif.com/workshops/esp-tflite-micro/introduction/) · [ESP-DL](https://docs.espressif.com/projects/esp-dl/en/latest/getting_started/readme.html)
