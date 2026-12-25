# Shaker results of 2026-12-22

[Shaker replay guide](shaker-replay.md) · [Bearing diagnosis](../bearing-diagnosis.md) · [Real bearing data](../research/real-bearing-data.md)

> **Status, 2026-12-22.** Measured on one afternoon with our own sensor on a shaker. No real bearing was involved.

A shaker is a loudspeaker for vibration: it moves a table exactly as a file tells it. We played recordings of damaged bearings into our sensor and asked whether the diagnosis still says the same as on the original file. This page gives the result, what the set-up changed, and what the test cannot show.

> **In short**
>
> - **The measuring chain works.** Sensor, node, USB and the diagnosis on the PC gave the same verdict as the original file for **34 of 36 recordings of real bearings**. The other two tipped at the 16 dB limit. The median of the largest score change was 0.66 dB.
> - **Simulated damage from 0.05 g upwards was named correctly in 12 of 12 windows**, with no suspect in 10 windows of healthy bearings, unbalance and wheel flat.
> - **7 of the 8 pass criteria that were checked are met.** The ninth, the blind test with 12 files, has not been done. The frequency response missed its limit: the set-up plays 2 to 4 kHz 3 to 7 dB too quietly, and no correction was applied.
> - **This does not show that the node finds damage on a machine.** The real recordings only repeat what the diagnosis already says about their files, right or wrong.

![Three charts. Top: the outer race score over a file with growing damage follows the model and crosses 16 dB in window 7 by hand and window 8 in the quieter automatic run. Bottom left: 144 scores of 36 real recordings lie on the line of no change, three tipped at the limit. Bottom right: the table moves about 0 dB at 160 Hz and 3 to 7 dB less between 2 and 4 kHz.](shaker-results.svg)

*How to read it. Top: each dot is one window of 10.65 s; above the dashed line the outer race is named. Bottom left: a dot on the dashed diagonal means the shaker changed nothing. Bottom right: below 0 dB the table moves less than the file asks for.*

## 1. Set-up

| Item | Value |
| --- | --- |
| Shaker | DynaLabs DYN-PM-100, SN A-10017, seven threads. A 10-32 stud slides in without gripping, so they are probably M6, not the M4 of the manual of 2019 |
| Drive | headphone output of the PC (Realtek), mono plug to BNC, **no divider**. The files are 11 times quieter instead and silent on the right |
| Level | Windows at −6 dB, digital gain 2.02, so that the 160 Hz tone gives 0.354 g RMS. Measured in the steady part: 0.351 g |
| Sensor | STEVAL-MKI208V1, ±4 g, FULL profile, board on COM14 and COM15. **Held on the table by a magnet** (noted after the series). A plain disc magnet, about Ø 10 × 2 mm (measured from two photos against the 25 mm board, ±0.5 mm), is glued to the middle of the underside with a clear adhesive. The board touches the table only through this disc and stands free around it. It is **not** the PCB 080A27 planned for the sensor head. The magnet sat directly on the shaker table, which is therefore magnetic. Grade and holding force are not known |
| Series | 26 recordings, 16:23 to 16:44, 19 min of data, 30.7 million samples, no FIFO, SPI, tag or dropped-sample errors |
| Drift | 160 Hz tone at the start and the end: 322.7 and 323.3 mg RMS including the fades, 0.2 % apart |

Before it, `growth-outer` was played by hand from VLC at 16:11. That run was about 9 dB stronger in 2 to 4 kHz. Player volume and knob position were not noted. Between the two runs the knob was turned up and then back to about the old position, but it is not known whether it matches exactly. **The note in the log of the series that the knob was unchanged since the manual run is therefore wrong.** It does not affect the series: its level was set with the 160 Hz tone after that and held within 0.2 %. The two runs cannot be compared in level.

## 2. Pass criteria

The criteria are those of the [guide, section 7](shaker-replay.md#7-pass-criteria), written before the first run and not changed.

| Check | Limit | Result | |
| --- | --- | --- | --- |
| Every recording | verified, no errors, Z at most 3.5 g | 26 of 26, highest 2.03 g | pass |
| Response 2–4 kHz **after correction** | ±3 dB, coherence 0.9 | −8.0 to −5.1 dB, coherence 0.23, **not corrected** | **fail** |
| Silent shaker, 2–4 kHz | 10 mg RMS | 5.7 and 5.6 mg | pass |
| Healthy, unbalance, wheel flat | no suspect | 0 of 10 windows | pass |
| Outer and inner race from 0.05 g | right race in every window | 12 of 12 | pass |
| Score against the model | within 6 dB | largest 5.4 dB, median 3.6 dB, always lower | pass |
| `growth-outer` | none in the first three, outer race in the last four windows | none in 1 to 7, outer race in 8 to 11 | pass |
| Real recordings | only borderline changes, median 1.5 dB | 34 same, 2 borderline, median 0.66 dB | pass |
| Blind test, 12 files | all 12 verdicts right | – | **not done** |

At 0.02 g the outer race stayed below the limit (13 and 15 dB), while the model finds it at 20 dB. In one window of `inner-0.25g` the model also names the rolling element, the measurement does not. The lower level in 2 to 4 kHz and the background explain that direction. This level was never part of the criteria.

## 3. Real recordings

| Set | Records | Same | Borderline |
| --- | ---: | ---: | --- |
| CWRU | 8 | 8 | – |
| Ottawa | 10 | 9 | `I-A-1`: the inner race stays, outer race and rolling element drop out |
| UORED | 12 | 11 | `H_12_0`, healthy: one of three false calls drops out |
| Paderborn (CC BY-NC 4.0) | 6 | 6 | – |

The diagnosis itself is wrong for some of the originals, for example for all six healthy UORED bearings, and the shaker repeats that faithfully. [Every record with all four scores](../../tools/research/shaker/results/2026-12-22/records.csv).

## 4. Events on the node (stage A)

| Run | Learning | Event caused by the damage |
| --- | --- | --- |
| By hand, louder | 30 s, partly during a disturbance | first at 97 s (X peak), lasting from 106 s |
| Automatic | `baseline reset` at 1.5 s | at 112 s (Z kurtosis) |

- The diagnosis on the PC is suspicious in the window that starts at 66 s (by hand) and 77 s (automatic), so it is **about 30 s earlier than the level comparison on the node**.
- **One false event by hand:** at 30 s, from a low-frequency disturbance that ended at 37 s. It also raised the learned limits, so Z never triggered in that run.
- The start and end chirps raise events of their own in nearly every file. They are not false alarms of a bearing. [All events](../../tools/research/shaker/results/2026-12-22/events.csv).

## 5. What the runs taught

- **Clock drift.** The oscillator of the sensor wanders by about 90 to 130 µs against the sound card within 30 s. At 3 kHz that is up to 0.4 of a period and destroys the coherence of a 30 s estimate. With the drift followed in 1 s steps the coherence is at least 0.95 and the response −7.0 to −2.6 dB in 2 to 4 kHz. The diagnosis is not affected. `make_signals.py response` still uses one clock and should get the tracking before its result is used for a correction.
- **Resonance.** A narrow dip and peak near 690 Hz also shows in the curve of the shaker manual of 2019. Nothing strong lies in 2 to 4 kHz.
- **The magnet carries the band.** All results were measured through the magnetic mount. It kept the diagnosis of the real recordings and showed no strong resonance in 2 to 4 kHz. This does not carry over to the 080A27, which has another mass and holding force. How much of the 3 to 7 dB missing there comes from the magnet and how much from the shaker is open: that needs the same series with the board bonded to the table.
- **Hum from the PC.** Without playback the table moves with lines at 60, 120, 180 and 240 Hz, not at multiples of 50 Hz. That points to the PC or a monitor through the audio output. In one recording with the output closed it was about four times stronger (58 against 13 mg RMS in 20 to 500 Hz), at the end of the series it was not. The cause is not proven. A divider at the plug would reduce it.

### Z has been restless since this set-up

Found on 2026-12-25, when four events on Z in a 10 min recording of a sensor thought to be at rest were looked at. Noise density in µg/√Hz, first 60 s or the whole recording if shorter ([all values](../../tools/research/shaker/results/2026-12-22/axis_noise.csv)):

| Recording without playback | X at 100 Hz | Y at 100 Hz | Z at 50 Hz | Z at 100 Hz | Z at 500 Hz | Z at 3.5 kHz |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 4, 16 and 18 December, bench | 75 to 78 | 65 to 68 | 99 to 110 | 101 to 104 | 96 to 99 | 90 to 95 |
| 22 December, on the shaker, before and after the series | 80 to 90 | 68 to 81 | 585 to 738 | **743 to 805** | 281 to 308 | 118 to 120 |
| 24 December, set-up not changed by the runs | 81 to 86 | 76 to 82 | 408 to 429 | **484 to 528** | 218 to 234 | 110 to 113 |
| Datasheet, typical (at most) | 75 (110) | 75 (110) | 110 (190) | 110 (190) | 110 (190) | 110 (190) |

- **What it looks like:** raised noise on Z only, strongest between about 40 and 200 Hz, with short two-sided pulses of 1 to 3 ms per half wave and up to about 1.3 m/s². In the 10 min recording of 24 December there are about 11 a minute above 0.6 m/s² (15 to 600 Hz, Butterworth of second order, run forwards; other filters give 8 to 12). They are no single wrong samples and do not follow the 64-sample blocks. X and Y show none, and neither do the quiet recordings up to 18 December.
- **Most likely cause:** the sensor still sits on the shaker table, and Z is the direction in which the table moves. The change begins with this set-up. On 22 December the hum lines at 60 Hz and its multiples are on Z as well, so the table did move without playback.
- **Not proven:** on 24 December these hum lines are gone, while the broad noise stays at about two thirds. The supply or the sensor itself could also disturb Z. Nobody has looked at the set-up since.
- **Check for a person:** switch the shaker amplifier off, or put the board on the bench, record 60 s and run `axis_noise.py`. Z must fall back to about 100. If it does not, suspect the sensor board.
- **Until then** no recording since 22 December counts as a resting sensor on Z: events, learned levels and quiet tests of these days contain this movement. Checks for lost samples, FIFO levels and computing times are not affected.

## 6. Limits

- One set-up with one magnet directly on the flat shaker table, one afternoon, one run per file. No repetition after dismounting the sensor. A painted, curved or rough machine surface can carry less.
- The speed pulses come from the file, not from a sensor.
- The sensor under test also set the level. There was no reference accelerometer.
- Damage in the simulated files follows the model of the same project.

## 7. Trace and rebuild

- **Raw data**, local only: `docs/lokal/shaker/messungen/2026-12-22/` (series), `2026-12-22-probe/` (five trial runs), `2026-12-22-hand/` (manual run). Each `.xyz` has a `.json` with times, SHA-256 of file and recording, output level, node status before and after, and the script hash. `log.jsonl` holds the same, one line per recording.
- **Tables** in the repository: [runs](../../tools/research/shaker/results/2026-12-22/runs.csv) with all hashes, [windows](../../tools/research/shaker/results/2026-12-22/windows.csv), [records](../../tools/research/shaker/results/2026-12-22/records.csv), [events](../../tools/research/shaker/results/2026-12-22/events.csv), [summary](../../tools/research/shaker/results/2026-12-22/summary.json).
- **Quiet files:** `docs/lokal/shaker/leise-mono/erzeugen.py` divides the left channel by 11 and silences the right one.

```powershell
python tools/research/shaker/run_series.py <quiet files> <out> <items> --port COM14 --shell COM15 --output "Kopfh" --gain 2.02 --max-peak 0.14
python tools/research/shaker/evaluate_series.py <out> --files <folder of the original files>
python tools/research/shaker/results_figure.py tools/research/shaker/results/2026-12-22 docs/diagnostics/shaker-results.svg
```

`run_series.py` stops when Z passes 3.5 g, when the stream stalls, when the output level changed between two files, or when a file is louder than allowed. It needs pyserial, the first two need NumPy and SciPy. The figure needs plain Python only.

## 8. Next

0. Find out why [Z is restless without playback](#z-has-been-restless-since-this-set-up).
1. Take the magnet off, put it back and repeat, to see how well the mount repeats. Then repeat with the board bonded to the table. The same files show directly what the magnet costs.
2. Add the divider, set Windows to 0 dB and mark the knob.
3. Put the clock tracking into `make_signals.py response`, correct the files and repeat the response check.
4. Do the [blind test](shaker-replay.md#blind-test) with 12 files. A second person draws them and keeps the key.
