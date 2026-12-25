# Replaying bearing damage on a shaker

[Results](shaker-results.md) · [Bearing diagnosis at a glance](../bearing-diagnosis.md) · [Order analysis design](../firmware/order-analysis-design.md) · [Wiring](../hardware/verdrahtung.md) · [Live view](../live-view.md) · [Scripts](../../tools/research/shaker/)

> **Status, 2026-12-22: first series measured, 7 of the 8 criteria checked are met; the ninth, the blind test, has not been done.** See the [results](shaker-results.md). They include the response, the noise and the level of our set-up. The predictions on this page come from a model of the sensor and the node's own 10 kHz resampler and were written before the measurement.

This page is the test plan: how files with simulated and recorded bearing damage are played into our own sensor, what the shaker can do, how to mount the board, and which result counts as a pass. It was written before the first run and is kept as it was; what came out is in the [results](shaker-results.md).

**In short:**

- **It works on paper, with a wide margin.** The test needs at most 2 g at the table. With about 0.28 kg moving mass that is 5.5 N, or 5.5 % of the 100 N of the DynaLabs DYN-PM-100. The envelope band of 2–4 kHz lies inside its 0–7.5 kHz.
- **The mounting decides, not the force.** A sensor board on corner screws or on soft tape can resonate inside 2–4 kHz. Bond it flat on a small, thick aluminium plate.
- **Low frequencies need the high-pass.** The stroke of 5 mm limits everything below about 60 Hz. All files pass a 15 Hz high-pass, and a shaft line below about 900 rpm cannot be replayed at its true level.
- **What can be tested today:** real sensor, SPI, full-rate recording and resampler, with the diagnosis on the PC. The firmware has the [diagnosis on trial](../firmware/bearing-core.md#on-the-node-the-diagnosis-in-the-background), but it needs speed pulses at GPIO1 that match the replayed file, and nothing supplies them yet ([section 2](#2-what-can-be-tested-now)).
- **It proves the chain, not the diagnosis.** The simulated damage comes from the same simulator the rules were built with. A pass does not show that real damage is found on a real machine ([section 9](#9-what-this-test-cannot-show)).
- **Recordings of real damage can be replayed too** ([below](#replay-recordings-of-real-damage)): 36 records from four public data sets. The test asks whether the diagnosis says the same after shaker and sensor as on the original file.

## 1. Data of the shaker

[Datasheet](https://www.sensor-test.de/assets/Fairs/2026/ProductNews/PDFs/DYN-PM-100_R9_compressed.pdf) of the **current** DYN-PM-100. Our unit, SN A-10017, is older and may differ. **Compare the label and the manual of the unit before the first run.**

| Value | Datasheet | Used here |
| --- | --- | --- |
| Force, sine | 100 N peak | at most 30 N peak in the script |
| Frequency | 0–7.5 kHz | 15 Hz to 5 kHz |
| Displacement | 5 mm peak to peak | at most 1.25 mm peak, half of the limit |
| Velocity | 1 m/s | at most 0.5 m/s |
| Acceleration | 60 g (bare armature: 100 N / 0.170 kg = 60 g) | at most 2 g |
| Armature, payload | 170 g, at most 1.5 kg vertical | payload about 0.11 kg |
| External signal | 1 V peak | at most about 0.13 V peak, set by a divider |
| Mounting | 7 × M6 helicoil, 10 mm deep: one in the centre, six on Ø 39 mm | plate on four of the outer six |
| Supply, cooling | 24 V DC, 5 A, natural convection | unchanged |

**Not found:** armature resonance, response curve, input impedance, gain at full knob, noise, stray field and screw torque. A search shows that a manual with an acceleration curve exists, but the sites that carry it refused automated access. Other published ranges for this model go up to 12 or 15 kHz (search summaries, not opened), so versions do differ. [Dewesoft's table](https://dewesoft.com/products/shakers/tech-specs) agrees with the datasheet values above. Ask DynaLabs for the manual and test report of SN A-10017.

## 2. What can be tested now

| Part of the chain | Now | Needs |
| --- | --- | --- |
| Sensor, SPI, FIFO, full-rate recording at 26.667 kHz | yes, `capture_xyz.py record --profile full` | – |
| Resampling to 10 kHz | yes. The PC uses the firmware's filter taps, and the device sends its own 1 s statistics and spectra for comparison | – |
| Bearing diagnosis on real sensor data | yes, **on the PC**, with `make_signals.py evaluate` | – |
| Speed pulses | known from the file, tied to the recording by two chirps | – |
| Event detection on the node (stage A) | yes, with `growth-outer` | – |
| Speed pulse at the node's input | not yet: the firmware captures pulses on GPIO1 while the diagnosis is on, but nothing feeds them from the file | the input stage of [section 3.5](#35-speed-pulse-at-33-v) |
| Diagnosis computed on the node | not yet with a replayed file. The firmware computes it after `bearing on` | speed pulses that match the file |

**How the speed gets in today.** Every file starts and ends with a 50 ms chirp. The evaluation finds both in the recording and maps the known pulse times onto it. This also takes out the sensor clock, which may be 2 % off ([IIS3DWB datasheet, page 5](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=5)). It **skips** the pulse capture and the common time base of the node, so those stay untested.

## 3. Feasibility

### 3.1 Acceleration against moving mass

`a = F / m` with 100 N, capped at 60 g:

| Moving mass | Example | Largest acceleration |
| ---: | --- | ---: |
| 0.17 kg | bare armature | 60 g |
| **0.28 kg** | plate Ø 60 × 10 mm (76 g), screws, sensor board and cable share (about 34 g, *assumed*, on the safe side) | **36 g** |
| 0.50 kg | larger fixture | 20 g |
| 1.67 kg | full payload | 6 g |

**Weigh the parts** and pass the result as `--moving-kg`. The mass does not limit this test, but a heavy or wide fixture brings resonances.

### 3.2 Stroke, velocity and the high-pass

A sine needs a peak displacement of `x = a / (2πf)²`:

| Peak level | Reaches 2.5 mm (limit) at | Reaches 1.25 mm (our limit) at |
| ---: | ---: | ---: |
| 0.3 g | 5.5 Hz | 7.7 Hz |
| 0.5 g | 7.0 Hz | 10.0 Hz |
| 1 g | 10.0 Hz | 14.1 Hz |
| 2 g | 14.1 Hz | 19.9 Hz |

- **Stroke, not velocity, is the limit.** With 0.28 kg, stroke limits below 60 Hz and force above it. Velocity would take over only for a lighter table (between 64 and 94 Hz when bare).
- **The high-pass is 15 Hz,** fourth order, applied forward and backward after the fades. At 15 Hz our stroke limit still allows 1.1 g.
- **What it costs:** a shaft line at 25 Hz loses 2 %, at 17.5 Hz 23 %, at 15 Hz half. The impacts at 3 kHz do not change.
- **The suspension resonance is not included.** It is unknown and can raise the motion at low frequency. The script therefore uses only half of the stroke, and the response is measured first.

The script integrates every signal and **refuses** one that exceeds a limit. It never lowers the level silently, because the level is part of the key.

### 3.3 Sensor range and noise

- **Set `range 4`.** The vertical axis carries 1 g of gravity, so the default ±2 g leaves 1 g for the signal. ±4 g leaves 3 g, and the files use at most 2 g. The setting is saved; set it back after the test.
- **Noise of the vertical axis** (Z) is 110 µg/√Hz, typical, and 190 at most ([datasheet, page 5](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=5)): 7.8 mg RMS up to 5 kHz, 4.9 mg in 2–4 kHz. X and Y have 75 µg/√Hz.
- **The shaker's own noise may be larger.** An amplifier with 80 dB signal-to-noise at full force would add about 2.6 mg RMS (*assumed*, unknown for this unit). Record the shaker switched on with a silent input: this noise sets the smallest damage level that can be replayed.
- **Sensor resonance at 7 kHz.** Distortion or a table resonance above 5 kHz can overload the sensing element, although the 10 kHz signal looks clean. Check the raw 26.667 kHz spectrum up to 13 kHz once per level.

### 3.4 Output level into the 1 V input

PC outputs reach about 1.4 V peak (headphone jack) to 2.8 V peak (line output of 2 V RMS), and studio interfaces more. **Do not connect them directly.** A divider at the BNC input makes overdriving impossible even with the knob at full gain:

| Output, peak at full scale | Divider | At the shaker | Largest acceleration at full gain, 0.28 kg |
| ---: | --- | ---: | ---: |
| 1.41 V | 10 kΩ / 1 kΩ | 0.13 V | 4.7 g |
| 2.83 V | 22 kΩ / 1 kΩ | 0.12 V | 4.5 g |

*Assumed:* 1 V drives 100 N at full gain, linearly, and the input resistance is well above 1 kΩ. Measure the open output with an oscilloscope at full scale and full volume first. With the divider, 2 g needs roughly half of the knob, which is easier to set than 5 % of it.

### 3.5 Speed pulse at 3.3 V

> [!WARNING]
> **Never connect the sound card to a GPIO.** Its output is AC-coupled and swings below ground. The ESP32-S3 input takes 0 to 3.3 V.

The right channel carries one 3 ms pulse per revolution. A transistor stage keeps the audio voltage away from the node:

```text
right channel ── 4.7 kΩ ──┬── base   NPN (BC547, 2N3904)
                          ├── 100 kΩ to GND
                          └── 1N4148, cathode at the base, anode at GND
collector ──┬── 4.7 kΩ to the node's 3V3
            └── D0 / GPIO1 (track A)          emitter ── GND
```

- The node sees 0 to 3.3 V from its own supply. The signal is inverted: the **falling**, driven edge marks the pulse.
- The stage needs at least about 1 V peak. Keep the volume fixed.
- **Check before connecting D0:** run the stage from a 3.3 V bench supply without the node and look at the collector with an oscilloscope. Expect levels between 0 and 3.3 V, one clean edge per pulse and no pulse missing in a minute.
- **Not needed today.** The firmware does not read D0. Build it with package 1.

## 4. Mounting

![Drawing to scale. A: aluminium disc Ø 60 mm from above with the 25 mm sensor board in the centre and four M6 screws on Ø 39 mm; two threads under the board corners stay free. B: section through two screws, disc 10 mm thick, screws M6 × 16 with 6 mm of thread in the 10 mm deep insert of the Ø 54 mm table. C: shaker 214.7 mm high and 168.5 mm wide on the bench, ribbon cable taped to the disc and fixed to a stand 50 to 100 mm away, adapter and XIAO on the bench. D: drive cable from the left channel through R1 to the BNC input, 1 kΩ to ground, right channel open.](shaker-setup.svg)

1. **Shaker off, knob at zero.** Measure the hole circle and the thread depth of our unit.
2. **Drill the disc:** four holes 6.6 mm with a 90° countersink to 13 mm on Ø 39 mm, at 60° and 120° spacing as in A. The unit has six threads there. The two others end up under board corners and stay free, so every screw can be reached with the board glued on.
3. **Screw the disc down** with four M6 × 16. The heads must not stand proud.
4. **Glue the sensor board** into the centre, sensor up, turned as in A. Let the glue cure fully.
5. **Plug in the ribbon,** tape it to the edge of the disc and fix it to the stand. Pull lightly on the board and the disc: nothing may move.
6. **Connect the drive cable** with its divider, then switch on.

**Only the blue sensor board goes on the shaker.** The STEVAL-MKI208V1 and the green MKIGIBV2 are not a fixed stack: a ribbon cable joins them. The adapter and the XIAO stay on the bench.

| Item | Do | Reason |
| --- | --- | --- |
| Plate | Aluminium disc, **Ø 60 × 10 mm**, four holes on Ø 39 mm for countersunk M6 | First bending mode about 14 kHz when free, clear of 2–4 kHz. A 100 × 100 × 5 mm plate would ring at 1.7 kHz |
| Screws | Four M6 × 16 countersunk, stainless A2, heads flush | 6 mm of thread in the 10 mm deep helicoil. **Longer than 20 mm would hit the bottom.** The board is 25 × 25 mm, ± 0.5 mm ([ST](https://community.st.com/t5/mems-sensors/how-can-i-get-the-dimension-of-steval-mki208v1k/m-p/235212)), so its edges just clear the four heads |
| Sensor board | Bonded over its whole area in the centre with a thin, hard film (cyanoacrylate, or epoxy for good). Check the underside for solder tails and flatten with epoxy | See the numbers below |
| Not: corner screws alone | – | A board held at its corners has its first mode at about 2.7 to 4.2 kHz (*estimate* for 20.4 mm between the holes, 1.6 mm FR4, with and without the plug) |
| Not: thick or soft tape | – | 0.5 mm of soft acrylic gives a contact resonance of about 3 to 9 kHz (*estimate* for 4 g). The kit's tape may work, the response shows it |
| Direction | Shaker upright, sensor facing up, Z axis is the direction of motion | `--axis 2` |
| Cable | Ribbon in a loose loop, taped to the plate edge, second fixing on a separate stand 5 to 10 cm away | A pulling cable adds force, noise and loose contacts at J1 |
| SPI | Keep 5 MHz and the kit's ribbon. Read the error counters with `status` before and after | Full rate needs more than 1 MHz |

- **Stray field.** The datasheet gives no value. Keep the plate and screws non-magnetic, and keep phones, cards and hard drives away. The sensor measures capacitively and should not react. Check it: offset and noise with the board in the hand, then on the table with the shaker off, then on with a silent input.
- **Ground loops.** PC, sound card, node and shaker share ground through USB and audio. Look for lines at 50, 100 and 150 Hz in the silent recording. If there are any, run the PC on battery or add an audio isolation transformer.

## 5. Measure the response first

The table does not follow the drive evenly: amplifier, armature, suspension and plate all shape it. The noise file measures this.

1. Play `calibration-160hz` with the knob at zero. Turn it up slowly until Z shows **0.50 g peak**, which is 4.9 m/s² peak or 3.47 m/s² RMS in the live view. **Mark the knob and do not touch it again.**
2. Record `response-noise` (15 Hz to 5 kHz, about 0.15 g RMS) and compute the response:

   ```powershell
   python -I tools/research/shaker/make_signals.py response <rec.xyz> --manifest <out>/signals.json --out response.csv
   ```

3. **Decide.** In 2–4 kHz: within ±3 dB, go on without correction. Between 3 and 12 dB, use the correction. A dip deeper than 12 dB or a coherence below 0.9 means the mounting is wrong: fix it, do not correct it.
4. Write the files again with `--response response.csv`, and check one file.

**The inverse filter is bounded:** it boosts by at most 12 dB, does not boost below 30 Hz and uses the measurement only from 20 Hz to 4.5 kHz. A deep notch therefore stays a notch. If the corrected drive exceeds full scale, the script refuses it. The response includes the sensor, which is flat within about 0.5 dB up to 4 kHz ([datasheet, page 21](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=21)). In the model, a peak of 15.6 dB at 2.6 kHz was measured to within 0.3 dB and corrected to within 0.2 dB.

Repeat the measurement after every change of mounting, cable or gain.

## 6. Test list

Default bearing of the study (9 balls, 8 mm, pitch 40 mm). The speed ramps from 1380 to 1620 rpm, so mains lines do not follow the orders. Each file holds 24 s and gives two cycle windows of 10.65 s. All files carry white noise of 10 mg RMS and a shaft line of 0.02 g.

| File | Content | Expected suspect | Score in the model |
| --- | --- | --- | --- |
| `healthy-1` to `-3` | noise and shaft line | none | at most 9.5 dB |
| `outer-0.02g`, `-0.05g`, `-0.10g`, `-0.25g` | outer race, even impacts, random slip | outer race | 21, 32, 41, 49 dB |
| `inner-0.02g` | inner race, 180° load zone | **missed: below the limit** | 12 to 13 dB |
| `inner-0.05g`, `-0.10g`, `-0.25g` | the same, stronger | inner race | 24, 32, 41 dB |
| `unbalance-0.30g` | shaft line of 0.3 g | none; a line of 0.3 g at order 1 of the raw spectrum | 9 dB |
| `wheel-flat-0.25g` | one impact per revolution | none; the shaft rule owns it | 9 dB |
| `growth-outer` | 40 s nearly healthy (3 mg), then growth to 0.3 g within 80 s | none at first, then outer race | suspect from window 7 of 11, where the level grows from 0.013 to 0.023 g |
| `blind-01` … | random case, level 0.05–0.25 g, speed and order | sealed | – |

The suspect threshold is 16 dB. The 0.02 g files are reported, not judged. `evaluate` applies the shaft-locked removal selected for the [firmware port](../firmware/order-analysis-design.md#21-rules-for-the-firmware-port).

### Run it

Write the files outside the repository. They are about 100 MB and can be rebuilt from the seed.

```powershell
python -I tools/research/shaker/make_signals.py write <out> --moving-kg 0.28
python scripts/capture_xyz.py record COMxx rec.xyz --profile full --seconds 45    # start this, then play the file
python scripts/capture_xyz.py verify rec.xyz
python -I tools/research/shaker/make_signals.py evaluate rec.xyz --manifest <out>/signals.json --name outer-0.10g
```

- **Playback:** a separate USB sound card at 48 kHz, volume at maximum and fixed, all enhancements off, and **not** the default device, so that no system sound reaches the shaker.
- **One recording per file,** started before playback and ended after it. For `growth-outer`, record 140 s.
- **Stage A on the node:** set `trigger on` and `trigger learn 30s`, start a session in the monitoring profile, play `growth-outer` and enter `baseline reset` within 5 s after the start chirp. Learning then ends before the growth starts. Both chirps can raise events of their own. Tried on 2026-12-22, see the [results](shaker-results.md#4-events-on-the-node-stage-a).

### Replay recordings of real damage

[replay_real.py](../../tools/research/shaker/replay_real.py) turns [public recordings](../research/real-bearing-data.md) into one WAV per data set, so **one recording covers all its records**. Do this after [section 5](#5-measure-the-response-first), with the same marked knob.

| Data set | Records, chosen before any measurement | Length | Speed | Licence |
| --- | --- | ---: | --- | --- |
| `cwru` | all 8 of the study: normal, inner race, outer race, ball | 97 s | constant, from the file | none stated, internal use |
| `ottawa` | first trial of 5 conditions, rising and falling speed (10) | 120 s | encoder | CC BY 4.0 |
| `uored` | first two bearings with inner race, outer race and ball faults, each healthy and damaged (12) | 144 s | constant, from the file | CC BY 4.0 |
| `paderborn` | healthy, outer and inner ring pitting at 1500 and 900 rpm (6) | 36 s | measured | **CC BY-NC 4.0, non-commercial**, always in its own folder |

```powershell
python -I tools/research/shaker/replay_real.py write <out> --cwru <dir> --ottawa <dir> --uored <dir> --response response.csv
python scripts/capture_xyz.py record COMxx rec.xyz --profile full --seconds 150    # playlist length plus 30 s or more
python -I tools/research/shaker/replay_real.py evaluate rec.xyz --manifest <out>/replay.json --name ottawa
```

- **What is compared.** `replay.json` holds the diagnosis of every record as written to the file. `evaluate` finds each record in the recording by its chirps and prints both diagnoses. **A wrong diagnosis that stays the same is a pass:** on the originals, healthy bearings raise false calls and some faults are missed, as in [the study](../research/real-bearing-data.md).
- **The vibration level is not the original one.** The records peak between 0.04 and several hundred units, and the units of Ottawa and UORED are not confirmed. Each is scaled to a peak of 1.5 g, with the factor in `replay.json`. The test therefore says nothing about the smallest damage that can be found. `--peak-g 0.3` plays the same records more quietly.
- **Refusal with `--response`.** The correction can raise the drive above full scale. Choose a lower `--peak-g`, not a higher limit.
- **Window.** The records last 4 to 10 s, less than a cycle window of 10.65 s, so each is evaluated as a whole, less 0.25 s at both ends. Content above 5 kHz is not played.

**In the model** (no shaker response, 125 µg/√Hz of noise, sensor clock 1.3 % fast, one noise seed):

| Condition | Same diagnosis (CWRU, Ottawa, UORED) | Median of the largest score change |
| --- | --- | ---: |
| Sound setup | 8 of 8, 9 of 10, 11 of 12; the other two are borderline | 0.2 to 0.4 dB |
| Peak 0.3 g instead of 1.5 g | 8 of 8, 9 of 10, 11 of 12 | 0.8 to 1.9 dB |
| Uncorrected resonance at 2.6 kHz (+15.6 dB) | 6 of 8, 9 of 10, 7 of 12 | 2.5 to 4.4 dB |
| Soft mounting, resonance at 900 Hz | 6 of 8, 8 of 10, 9 of 12 | 2.6 to 3.5 dB |
| Very soft mounting, resonance at 400 Hz | 0 of 8, 4 of 10, 2 of 12 | 8.7 to 16.7 dB |

Paderborn (CC BY-NC): 6 of 6 the same in the sound setup, median 0.4 dB. The score change shows a poor mounting earlier than the diagnosis does, so `evaluate` warns above a median of 1.5 dB. At a lower `--peak-g` the noise alone can reach this limit. That makes the test useful for **comparing mountings**: adhesive, magnet and the external sensor head with the same file.

### Blind test

1. A second person runs `write <out> --blind 12 --key <sealed place>/key.json` and keeps the key. The script draws the secret seed itself and prints the SHA-256 of the key.
2. Note the hash. The tester gets only `<out>`. Its `manifest.json` holds speed pulses and chirp times, but no case, level or seed.
3. The tester records and evaluates all files, writes down one verdict per file and hands it over.
4. Only then open the key and check its hash (`Get-FileHash`).

## 7. Pass criteria

First measured on 2026-12-22: [results](shaker-results.md).

*Proposed. Agree on them before the first run and do not change them afterwards.*

| Check | Pass |
| --- | --- |
| Every recording | `verify` passes, no FIFO, SPI or dropped-sample errors, no value beyond 3.5 g on Z |
| Response in 2–4 kHz after correction | within ±3 dB, coherence at least 0.9 |
| Silent shaker | noise in 2–4 kHz at most 10 mg RMS; note any mains lines |
| `healthy`, `unbalance`, `wheel-flat` | no suspect in any window |
| `outer` and `inner` from 0.05 g | right race in every window, no wrong part |
| Score against the model | within 6 dB for 0.05 g and above. More means a mounting or noise problem |
| `growth-outer` | nothing in the first three windows, outer race in the last four |
| Real recordings | no diagnosis changed except borderline ones (original score within 3 dB of the threshold), median of the largest changes at most 1.5 dB |
| Blind test, 12 files | all 12 verdicts right (no suspect counts as right for healthy, unbalance and wheel flat) |

Twelve of twelve still allows a true rate as low as 78 % (95 % confidence). For a false alarm rate, record about 50 healthy windows with different `--seed` values: none in 50 means below 6 %.

## 8. Safety

- **Knob at zero** before switching on, before plugging or unplugging any cable and before every new file set. Connect the signal cable first, then switch on.
- **Fixed limits:** 2 g at the table, divider in the cable, marked knob. Do not work around a refusal of the script.
- **Hearing.** Impacts and noise at 2–4 kHz lie where hearing is most sensitive. Wear hearing protection, close the door and keep your ear away from the table.
- **Loose parts.** Tighten the plate screws, pull on the sensor board by hand, and wear safety glasses. Keep fingers and cables off the moving table. Use the screw torque from the manual.
- **Heat.** At 6 % of the rated force little heat is expected. Still touch the housing every 10 minutes. Room at 5 to 35 °C, vents free.
- **Unplugged sensor.** If the recording stops, `status` shows errors or Z no longer reads about 1 g, turn the knob to zero first and only then look at the cable. Without the sensor nobody sees the level.
- **Stop at once** on rattling, a hard knock (the armature hits its stop), a changed sound, smell, a housing too hot to touch, a red or error display or a Z value above 3.5 g (gravity included).
- **People with pacemakers** keep away from the magnet.

## 9. What this test cannot show

- **Whether real damage is found.** The simulated impacts have 3 kHz ringing and 0.7 ms decay. The replayed real records only repeat what the diagnosis already says about their files, at another level and with the noise of the original sensor in them. Real damage was tested only on [public recordings](../research/real-bearing-data.md), where healthy bearings also raised false calls.
- **The path through a machine:** housing resonances, distance, several sources at once. The shaker puts the signal straight under the sensor.
- **Real speed changes:** load steps, torsion, slip that depends on load. The files only ramp smoothly.
- **The sensor mounting on a machine** (magnet, screw, adhesive, paint, cable), and the external sensor head, which is a different board.
- **Three axes.** The shaker moves one. X and Y show cross-axis motion only.
- **The speed input of the node,** until the stage of [section 3.5](#35-speed-pulse-at-33-v) exists.

*Next step with more value:* record healthy machines and a small test rig with damaged bearings using our own sensor.

## 10. Missing parts

| Part | For | Note |
| --- | --- | --- |
| Aluminium disc Ø 60 × 10 mm, drilled | mounting | check the hole pattern on our unit first |
| 4 × M6 × 16 countersunk, A2 | mounting | ISO 10642 |
| Cyanoacrylate or thin epoxy | sensor board | a spare sensor board is sensible: removal can destroy it |
| USB sound card, stereo, 48 kHz | drive and pulses | fixed output level |
| Cable to BNC with divider 22 kΩ or 10 kΩ / 1 kΩ | drive | choose after measuring the output |
| BC547 or 2N3904, 1N4148, 2 × 4.7 kΩ, 100 kΩ | speed pulse | only with package 1 |
| Stand or clamp for the ribbon | cable relief | – |
| Hearing protection, safety glasses | safety | – |
| Oscilloscope, scale | output level, moving mass | probably in the lab |
| Reference accelerometer, optional | independent level and response | without it, the sensor under test also sets the calibration (±2 % sensitivity, [datasheet, page 5](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=5)) |

## 11. Assumptions

- SN A-10017 matches the current datasheet, its armature resonance lies above 5 kHz, and its external input and gain are linear.
- Moving mass 0.28 kg, board 25 × 25 × 1.6 mm and 4 g with its plug (thickness and weight not measured), FR4 with 20 GPa. The plate and board resonances are textbook formulas, not measurements.
- The check in the scripts uses a flat shaker except where a test adds a resonance at 2.6 kHz, white sensor noise of 110 µg/√Hz and a sensor clock that is 1.3 % fast. It has no shaker noise, distortion or mains hum.
- The scores depend on the seeds. One file per level is an example, not a detection rate.

## 12. Reproduce

```powershell
python -I tools/research/shaker/test_make_signals.py     # one process, 1 to 2 minutes
python tools/research/shaker/setup_drawing.py            # drawing of section 4, needs fontTools and Bahnschrift
python -I tools/research/shaker/test_replay_real.py      # synthetic records in the CWRU format, under a minute
```

The tests need NumPy and SciPy.

The test runs every file in memory through the sensor model, the firmware's resampler taps and `analysis.analyse`, and checks verdicts, displacement, velocity, force and level. It also covers the high-pass, the pulse timing, the inverse filter and the sealed key.
