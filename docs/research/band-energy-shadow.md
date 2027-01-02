# Band energies in shadow mode

[Project overview](../../README.md) · [Improving fault detection](../firmware/fehlererkennung-verbessern.md) · [Detection architecture](../firmware/detection-architecture.md) · [Compact learned set](compact-learned-set.md) · [Research report](detection-improvements.md)

**Research prototype · 16 December 2026. Firmware band telemetry is now available in an opt-in build. Board measurements are pending.**

The prototype is [`scripts/research/band_energy.py`](../../scripts/research/band_energy.py) with tests in [`tests/test_band_energy.py`](../../tests/test_band_energy.py). It computes four frequency bands per axis from the node's own Welch spectrum and runs them beside stage A and stage C. **Shadow** means that the bands are learned, judged and reported, but never start an event, hold one open or change what the time channels learn.

## In short

- **The bands can be computed on the node as designed.** The float32 model agrees with the spectra the device sent in 510 windows to within 9·10⁻⁶ (relative). It is not bit-exact.
- **Broad bands see weak tones earlier than the time features, but less clearly than a matched band.** In a simulated growing tone, stage A with its default floors reacted only at the largest amplitude, after 26 s. The bands reacted after 4 to 8 s at that amplitude, and at a quarter of it some band settings still did.
- **Quiet levels drift more in single bands than in RMS.** Between two times of day, the 200–1000 Hz band of Y changed by 22 % in one recording and 31 % in another, while Y RMS changed by 8 % and 18 %. The 20 % limit of the stage C prototype is therefore too tight for bands. Start with 40 %.
- **Cost:** the opt-in firmware sends 111 B/s. The earlier FFT alone took **58 ms per second**. The proposed learned sets would add 588 KiB PSRAM and bring telemetry up to 190 B/s. See [the implementation](#firmware-implementation) for the costs of band values.
- **Recommendation: build it in shadow mode.** The benefit on a real machine is not shown yet. Only 8.5 minutes of full-rate recordings exist, so **nothing here says how often the bands would raise false alarms**.

## Bands

Adjacent bands share an edge, so nothing between the outer edges is lost. The lowest edge, 10 Hz, keeps clear of gravity. The highest, 4500 Hz, is the pass edge of the resampler.

| Preset | Band 1 | Band 2 | Band 3 | Band 4 |
| --- | --- | --- | --- | --- |
| `machine` | 10–200 Hz | 200–1000 Hz | 1000–2400 Hz | 2400–4500 Hz |
| `rail-carbody` | 10–40 Hz | 40–150 Hz | 150–600 Hz | 600–2000 Hz |
| `rail-bogie` | 10–80 Hz | 80–400 Hz | 400–1500 Hz | 1500–4500 Hz |
| `rail-axlebox` | 10–200 Hz | 200–1000 Hz | 1000–2400 Hz | 2400–4500 Hz |

The firmware uses the `machine` edges in every preset. These edges are proposals based on the research recordings. All results below use `machine`. Set the edges for a mount from its first full-rate recording. The sensor's real sample rate was 0.54 % above nominal in the 24 h quiet test, which shifts a 4500 Hz edge by 24 Hz. That does not matter for bands this wide, but it would for a band of a few hertz.

## From power sums to a channel value

1. [`spectrum.cpp`](../../main/spectrum.cpp) adds `re² + im²` per bin for the 4 or 5 segments that end in a window (3 in the first window).
2. The band sum adds the bins `first ≤ bin < end` in float32, in ascending order.
3. The channel value is `sqrt(sum × 1/segments × 16/(3 N²))`, with N = 4096. That is the RMS of the band in m/s².

The value is an RMS and not an energy for two reasons: it has the unit of the RMS channel, and the squares of adjacent bands add up. The decision is the same quantity on another scale.

There are two ways to form the sum:

| Option | How | Consequence |
| --- | --- | --- |
| A | One pass over the finished power sums | Simple, but the sums cover the **spectrum interval**. The rail presets use 5 s and 10 s |
| **B** | One accumulator per band, filled while each segment is transformed | Always 1 s, independent of the spectrum interval. Reads no PSRAM again |

Both agree to 8·10⁻⁷. The prototype recommended B for the band sums. The firmware applies A to independent 1 s sums so the same bins also give the strongest bin and amplitude of the window.

### Comparison with the device

Three recordings contain the device's own 1 s spectra. The table shows the largest relative difference over 12 bands and all windows.

| Recording | Windows | Float32 model against device | Float64 against device | Option B against A |
| --- | --- | --- | --- | --- |
| `stage3-quiet60` | 60 | 6.1·10⁻⁶ | 6.4·10⁻⁶ | 7.3·10⁻⁷ |
| `stage3-tap` | 300 | 8.9·10⁻⁶ | 9.9·10⁻⁶ | 7.3·10⁻⁷ |
| `prov-noise-150s` | 150 | 2.5·10⁻⁶ | 4.7·10⁻⁶ | 8.4·10⁻⁷ |

The model follows the FFT assembly of ESP-DSP, including its fused multiply-adds, with the full-size FFT that the firmware used until 2027-01-02. The [half-size FFT](../firmware/datenpfad-und-verarbeitung.md#71-what-the-fft-computes) since then rounds differently. The remaining difference has at least one known source: the model rounds a float64 resampler to float32, while the device filters in float32. A replay in `events.py` must therefore **take the band values from the frames**, as it does with STATS, and can then check the learned set and thresholds exactly.

## How the channels feed stages A and C

| Step | Time channels today | Shadow bands |
| --- | --- | --- |
| Learned set | Hybrid set per channel | Same structure, 12 more |
| Band | Median, spread, quantiles every 10 learned windows | Same function and timing |
| Trigger line | `max(hi + k × spread, floor)` | `max(hi + k × spread, (1 + r) × center)`, r = 0.25 |
| Drops | Optional | None |
| Learning gate | Pauses during an event | Pauses during a **stage A** event; a band beyond its end line skips only itself |
| Verdict | Starts events | Reported only |
| Stage C | Drift notice at 20 % | Shadow drift bit at 40 % |

The floor is relative because band levels differ by orders of magnitude between mounts. With r = 0 the model equals `events.Band` without floors and drops, window by window (unit test). The trend part equals the stage C prototype ([page](stage-c-prototype.md)); its test is skipped until that branch is merged and passed here against commit `5d3e0c3`.

**Known weakness:** like stage A without stage B, a shadow band that steps up and stays there never learns the new level.

## Replay results

### Recordings with native samples

| Recording | Learning | Armed windows | Stage A events | Hit by a band | Band episodes outside stage A events | Drift notices |
| --- | --- | --- | --- | --- | --- | --- |
| `stage3-quiet60` | 30 s | 28 | 0 | – | 0 | 0 |
| `stage3-tap` | 120 s | 178 | 10 | 10 | 2 | 0 |
| `prov-noise-150s` | 60 s | 88 | 0 | – | 4 | 0 |

- The result is the same for r = 0 and r = 0.25. With r = 0.5 the four episodes in `prov-noise-150s` disappear.
- Stage A runs here with its window path only, not the 100 ms path.
- At r = 0.25 all six episodes outside stage A events are in band 1 (10–200 Hz), mostly on Z. One lies directly before a tap. The cause of the others is unknown. Band 1 is also the least steady band: its spread is 3–17 % of the level, against 0.7–2.6 % in bands 2 to 4.
- The taps show that the bands do not miss what stage A sees. They do not show a benefit, because stage A already finds all ten.
- Segments overlap by half and reach up to 0.41 s into the previous window. A tap can therefore raise the band in the window after it.

### Simulated growing tone

A 2700 Hz tone like the one in the [research report](detection-improvements.md), and three other frequencies, were added to the recorded quiet X axis before the resampler. The tone grows linearly over 27 s. The table shows seconds from its start to the first window above a line. "–" means never.

| Tone | Final amplitude | Stage A, default floors | Time features, no floors | Bands, r = 0 | Bands, r = 0.25 | Single band 2400–3200 Hz, r = 0.25 |
| --- | --- | --- | --- | --- | --- | --- |
| 150 Hz | 0.03 m/s² | – | – | 19 | 19 | – |
| 150 Hz | 0.06 m/s² | – | 24 | 12 | 12 | – |
| 150 Hz | 0.12 m/s² | 26 | 12 | 5 | 5 | – |
| 600 Hz | 0.03 m/s² | – | – | 14 | 18 | – |
| 600 Hz | 0.06 m/s² | – | 25 | 6 | 9 | – |
| 600 Hz | 0.12 m/s² | 26 | 13 | 4 | 6 | – |
| 2700 Hz | 0.03 m/s² | – | – | 14 | – | 20 |
| 2700 Hz | 0.06 m/s² | – | 23 | 7 | 16 | 10 |
| 2700 Hz | 0.12 m/s² | 26 | 13 | 5 | 8 | 6 |
| 3800 Hz | 0.03 m/s² | – | – | 13 | – | – |
| 3800 Hz | 0.06 m/s² | – | 24 | 7 | 15 | – |
| 3800 Hz | 0.12 m/s² | 26 | 12 | 5 | 8 | – |

- At 0.005 and 0.012 m/s² nothing reacted. Without a tone nothing reacted either, over 28 s.
- **Part of the gain comes from the floors.** Compare the bands with the time features without floors as well: at 0.12 m/s² the lead is then 4 to 9 s instead of 18 to 22 s.
- **A wide band dilutes a narrow fault.** At 2700 Hz and r = 0.25, the matched 800 Hz band reacts earlier than the 2100 Hz wide band 4. In exchange it is blind at the other frequencies.
- The CITEF result of the research report (56 of 56 fault windows) used one band of 1.8–4.0 kHz chosen for that rig. The data is not stored locally, so it was **not repeated** with these bands.

### Level changes over hours

Monitoring recordings contain no continuous samples, so no band series over hours exists. They do contain 10 kHz event data. Its first 1.6 s lie mostly before the trigger and show the band levels at a few times of day.

| Recording | Compared | Y RMS | Y 10–200 Hz | Y 200–1000 Hz | Y 1000–2400 Hz | Y 2400–4500 Hz |
| --- | --- | --- | --- | --- | --- | --- |
| 24 h quiet test | Median of hours 15.5–16.0 against hour 1.6 | +8 % | +19 % | **+22 %** | +16 % | −2 % |
| 26 h hybrid test | Hour 10.0 against hour 12.6 | +18 % | +24 % | **+31 %** | +21 % | +5 % |

Each row rests on one or a few snapshots, and the recordings used ±2 g and ±8 g. The size is therefore approximate. The direction is the same on X. The change sits below 2400 Hz, and the total RMS understates it. The cause is open.

### Slow growth (synthetic)

Quiet windows were drawn at random for 6 h, and X band 4 grew by 10 % of its start level per hour after 1 h of learning. The base is two minutes long, so the trial shows the reaction and says nothing about false notices.

| Detector | Result |
| --- | --- |
| Stage A judgement on the band | Never above the line. Its center absorbed 91 % of the growth |
| Stage C, limit 20 % | Notice after 2.1 h |
| Stage C, limit 40 % | Notice after 4.1 h |

As with the time channels, only a fixed reference sees slow growth. A 40 % limit costs two hours here and leaves room for the 31 % natural change.

## Frame format

The proposal uses two additional **non-final STATUS frames**. The firmware sends the values frame only, with band set 1, state 0 and four zero masks. The rotating channel frame is reserved for shadow learning. Older capture tools and XYZ Live skip unknown non-final STATUS flags when the body has 41 to 104 bytes.

**Values**, flag 16, one per window, 80-byte body:

| Field | Type |
| --- | --- |
| Flag 16, layout 1, band set, state (1 armed, 2 stage A event open) | 4 × u8 |
| Segments | u16 |
| Channel masks: above, outside, learned, drift | 4 × u16 |
| Band RMS, X1 to Z4 | 12 × f32 |
| Strongest bin and its amplitude, per axis | 3 × (u16, f32) |

**Channel**, flag 32, one channel per window in turn, so all 12 repeat every 12 s, 48-byte body:

| Field | Type |
| --- | --- |
| Flag 32, layout 1, band set, channel | 4 × u8 |
| First bin, end bin | 2 × u16 |
| Learned windows, set size | 2 × u32 |
| Center, spread, lo, hi, on, off, reference center, EWMA / limit | 8 × f32 |

| Stream, with envelope and header | Bytes per second |
| --- | --- |
| Values (firmware) | 111 |
| Channel | 79 |
| Both (proposal) | 190 (+19 % on the 1,013 B/s of monitoring) |
| Full 1 s spectrum, three axes | 25,065 (132 times as much) |

190 B/s is 6.0 GB per sensor and year. Sending the channel frame only when a band changes would lower that towards 3.5 GB.

The rotating frame samples each channel every 12 s, while a band can change every 10 windows. A checker therefore recomputes every band from the values and the learned mask, and compares it whenever a channel frame arrives. The frame index names the window.

## Cost on the ESP32-S3

Calculated unless marked as measured.

| Resource | Per channel | 12 channels |
| --- | --- | --- |
| Learned set, PSRAM (`History` in [`monitor_learned_set.hpp`](../../main/monitor_learned_set.hpp)) | 49.0 KiB | **588 KiB** of 5,139 KB free (measured) |
| Stage C state, RAM | 52 B | 0.6 KiB |
| Snapshot scratch for the band task | shared with the time channels | 0 |
| Band sums, core 1 | about 0.1 ms per window | 0.5–1.2 ms per window (option B, 4–10 cycles per bin) |
| Band recompute, core 0, every 10 windows | 3 ms (1 h horizon), 11 ms (24 h) | 40 ms, 133 ms, scaled from the [estimate](compact-learned-set.md#recommendation) for 9 channels |
| **Spectrum in the monitoring profile, core 1** | – | **58 ms per window (measured 2026-12-04)**, about 6 points on top of the measured 13 % |

The learned set takes 49 KiB and not the 44 KiB of the research page, because the firmware adds 600 spare values and two spare blocks.

## Recommendation

1. **Build the shadow channels** with option B, four bands per axis, r = 0.25 and a stage C limit of 40 %.
2. **Keep them out of every trigger** until the conditions below are met.
3. **Record first.** A band history over days is the result this step is for.
4. **Add a narrower fifth band only on evidence,** when a full-rate recording shows a resonance.

A band may leave shadow mode for a mount when:

- at least seven days of band values exist for that mount, including its normal operating states
- the replayed false rate at the chosen `r` is acceptable to the operator
- the band reported something useful that the time channels missed or reported later

## Firmware implementation

Enable **Component config → Vibration analysis → Send shadow frequency-band values** (`CONFIG_XYZ_SHADOW_BANDS=y`) and build. The option defaults off. With it on, both XYZ profiles run the FFT and emit one values frame per complete 1 s window, including at `spectrum 0`. The spectral output interval still governs only the full SPECTRUM frames. Monitor INFO still advertises interval 0.

Each segment is transformed once per axis and contributes to the independent band power sums for the second containing its last sample. A segment that finishes processing after the window boundary keeps its original window, index and timestamp, including when STOP follows the boundary or the spectrum interval changes. One outstanding values frame is buffered. The index shows any window skipped under transport backpressure.

The opt-in build adds 24,588 bytes of static PSRAM for the band power sums, plus the small frame slot and state. Refer to the estimates above for future learned sets and the earlier FFT measurement. Measure the actual cost of the new path on the board before changing the default.

See the [STATUS layout](../usb-schnittstellen.md#shadow-frequency-band-values). The data path only produces telemetry. The learned sets, thresholds, drift status, presets beyond `machine`, and display remain follow-up work.

## Further firmware work

| Step | Change | Check |
| --- | --- | --- |
| 1 | 1 s band values and the `machine` table are implemented. Add any further table after collecting a recording from its mount | Compare the band values with the recorded native samples |
| 2 | The opt-in build runs Welch in monitoring and sends the band values | Compare 60 s profile runs, then run monitoring for 1 h before considering field use |
| 3 | The values frame and `capture_xyz.py` decoder are implemented. Activation is a build option | Old tools ignore the frame |
| 4 | Shadow learned sets, thresholds and the channel frame | `events.py check` compares every band |
| 5 | Stage C state, after stage C itself is in the firmware | Same model as `stage_c.py` |
| 6 | Band history in XYZ Live and on the gateway | Reading a 24 h recording |

Points to watch:

- **The last segment is late.** It can finish up to three blocks (about 7 ms) after the window ends, while stage A judges the window at once. Keep the window number and stage A's event state until the band values are complete, then judge the shadow channels.
- **Two spectrum intervals.** The full spectrum keeps its 1 to 3600 s interval. The band accumulators always close after 1 s and keep running when the interval is 0.
- **Changing the band table** must clear the shadow sets and raise the band set number.
- **Steps 1 to 3 are useful alone.** They already give the history, and every threshold can be replayed from the values later.

## Limits

- 8.5 minutes of full-rate data from one quiet bench, with learning times of 30 to 120 s instead of 1 h.
- No machine, no vehicle and no real fault.
- The CPU numbers for the new code are estimates.

## Reproduce

Check a full-rate recording from the opt-in firmware. Complete windows must have the expected segment count and all twelve RMS values must match within 3·10⁻⁵ relative tolerance plus 10⁻⁸ m/s² absolute tolerance.

```powershell
.venv\Scripts\python.exe -m scripts.research.band_energy --check-recording full.xyz
```

From the repository root, with the local research recordings in `docs/lokal/`. The run takes about four minutes.

```powershell
.venv\Scripts\python.exe -m scripts.research.band_energy docs\lokal\aufnahmen --event-raw docs\lokal\ruhetest\quiet-24h-20261211.xyz docs\lokal\ruhetest\hybrid-26h-20261213.xyz.partial --out band-energy.json
```
