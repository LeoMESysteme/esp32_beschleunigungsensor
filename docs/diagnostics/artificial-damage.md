# Artificial damage in real recordings

[Bearing diagnosis](../bearing-diagnosis.md) · [Real bearing data](../research/real-bearing-data.md) · [Shaker results](shaker-results.md)

> **Status, 2026-12-22.** Computed damage in public recordings from lab test rigs, evaluated on the PC. Neither our sensor nor a target machine was involved.

How weak may bearing damage be before the diagnosis misses it? To find out, computed impacts of known strength were added to recordings of healthy bearings. The strength is given in dB against the vibration of the machine itself between 2 and 4 kHz: at −8 dB the damage has 40 % of its amplitude. The page also tells why a more elaborate, physical model of the bearing was rejected.

> **In short**
>
> - **The diagnosis is sensitive enough.** Artificial race damage in real healthy recordings is named from about −8 dB on. The scale is the machine's own level between 2 and 4 kHz. At that strength it raises the level in 2 to 4 kHz by only 0.6 dB, which a level alarm would not notice.
> - **Real misses have another cause than weak signals.** All 12 Ottawa ball faults are above that limit and none is named. Their signal does not have the regular pattern that the rules and the simulator assume.
> - **The physical bearing model is rejected for this use.** Fitted to one CWRU file, it missed the level of the six others by 15.5 dB on average. The simple simulator missed it by 5.6 dB.
> - **Use artificial damage** for sensitivity tests, for comparing rules and for checking the firmware. **Do not use it** to judge ball faults or to estimate false alarms.

![Three charts. Top left: the share of recordings in which artificial damage is named rises from 0 at -16 dB to 98 % at -8 dB for the outer race, 77 % for the inner race and 44 % for the rolling element, and to 91 % or more at -4 dB. Top right: the physical model is up to 28 dB off for six CWRU files, the simple simulator within 6 dB for five of them. Bottom: the real faults of four data sets on the same scale, nearly all right of -8 dB, with every Ottawa ball and outer race record not named.](artificial-damage.svg)

## 1. What was done

The [protocol](../../tools/research/bearing_model/PROTOCOL.md) was written before the first result. No rule was tuned.

- **Hosts:** 73 recordings of healthy bearings from CWRU (1), Ottawa (12), UORED (20) and Paderborn (40, CC BY-NC).
- **Damage:** outer race, inner race or rolling element, eight strengths, placed at the true shaft angle of the recording. The scale is the RMS of the damage against the RMS of the machine, both in 2 to 4 kHz.
- **Diagnosis:** the rules of package R with the shaft-locked envelope removed, as planned for the firmware.
- **Found** means that the damaged part is named and was not named before the damage was added.

## 2. Weakest damage that is found

Hosts that name the part without damage are left out, so the counts are below 73.

| Strength | Outer race | Inner race | Rolling element | Rise of the level in 2 to 4 kHz |
| --- | --- | --- | --- | --- |
| −16 dB | 0 of 60 | 0 of 61 | 0 of 57 | 0.1 dB |
| −12 dB | 16 of 60 | 5 of 61 | 1 of 57 | 0.3 dB |
| −8 dB | **59 of 60** | 47 of 61 | 25 of 57 | 0.6 dB |
| −4 dB | 60 of 60 | **57 of 61** | **52 of 57** | 1.5 dB |
| 0 dB | 60 of 60 | 58 of 61 | 56 of 57 | 3.0 dB |

- **Shape of the impact:** with impacts from the physical model the limits stay within one step of 4 dB (CWRU, UORED and Paderborn hosts).
- **Wrong part:** near the limit a second or a wrong part is named in up to 6 hosts (inner race at −8 dB, 6 of 61; rolling element at −4 dB, 6 of 57). With impacts from the physical model it is up to 13 of 45 (rolling element at −4 dB).
- **Learned level:** on Paderborn the two-step rule with a learned healthy level finds the damage from the same strength as the rule without it.
- **Healthy hosts:** 19 of 20 UORED recordings name a part although the bearing is healthy. Artificial damage cannot explain or remove these false alarms.

## 3. Real damage on the same scale

The excess is the energy of the damaged recording over the healthy level of the same machine and condition. For UORED it is the same bearing before its fault, for the other data sets another bearing.

| Data set and part | Excess, median | Named | Comment |
| --- | --- | --- | --- |
| CWRU races | +24 dB (inner), +29 dB (outer) | 5 of 5 | far above the limit, an easy test |
| CWRU ball | +28 dB | 1 of 2 | only two files |
| Ottawa inner race | +9 dB | 12 of 12 | |
| **Ottawa ball** | −2 dB | **0 of 12** | artificial ball damage of that strength is found in 12 of 12 Ottawa hosts |
| Ottawa outer race | not louder than healthy | 0 of 12 | no excess in this band |
| UORED outer race | +6 dB | 7 of 10 | the file speed of many UORED records is wrong |
| UORED inner race | +16 dB | 10 of 10 | no evidence: 1 of 10 with the speed read from the signal |
| UORED ball | +12 dB | 7 of 10 | |
| **UORED cage** | +22 dB | **0 of 10** | far above the limit and never named |
| Paderborn races | +1 to +2 dB | 153 of 160 | in 40 records at 900 rpm the damaged bearing is quieter than the healthy one, still 36 of 40 named. The count is 77 outer and 76 inner; the [first test](../research/real-bearing-data.md) had 79 and 74, with the shaft lines left in |

**What follows:** a finer threshold would not find the missed real faults. They need another pattern (balls and cages), another frequency band (Ottawa outer race) or a correct speed (UORED).

**Limit of this comparison:** the excess contains everything that differs between two recordings, such as mounting, and not only the damage.

## 4. The physical model

[model.cpp](../../tools/research/bearing_model/model.cpp) computes shaft, housing and every ball as masses and contact springs. A ball drops into a pit of the real width and strikes its far edge. One CWRU file (131, outer race, 0.18 mm) fixed the resonance and the gain, and six files were predicted.

| Criterion | Physical model | Simple simulator |
| --- | --- | --- |
| Files with at least 3 of 4 criteria met (4 needed) | 0 of 6 | 0 of 6 |
| Mean level error | 15.5 dB | 5.6 dB |

- **Pit size:** in the model a pit of 0.53 mm is about 20 dB louder than one of 0.18 mm. In the real outer race files the two are equally loud.
- **Place:** at 90° from the load the model is nearly silent. The real file (145) is louder than the one in the load zone.
- **Balls:** the model gives a clean, strong ball pattern. The real ball files score 35 to 45 dB lower.
- **It is not a programming error of the time step or the rate:** half the step changes the result by less than 0.01 dB, and the impacts come at the computed orders. Fifteen other resonances do not rescue it either.
- **The simple simulator is no realistic model.** It also fails on every file. Its level is closer only because it ignores the size of the pit.

Reasons that the test cannot separate: the real load of the CWRU rig is not known, the pits may be shaped differently, and the housing may respond differently for each place.

## 5. Limits

- The artificial damage is regular. Real damage is often not, above all on balls.
- The healthy recordings come from test rigs, not from the target machine.
- With 10, 5 and 4 usable hosts for some parts, single UORED numbers are uncertain. The tables hold the 95 % intervals.
- The model has no cage forces, lubricant or tilting ball axis.

## 6. Rebuild

```text
clang++ -std=c++20 -O2 -D_CRT_SECURE_NO_WARNINGS -o model.exe model.cpp
clang++ -std=c++20 -O2 -D_CRT_SECURE_NO_WARNINGS -DSTEPS_PER_OUTPUT=16 -o model-half.exe model.cpp
python -I inject.py DATASETS results/injected-simple.csv
python -I inject.py DATASETS results/injected-model.csv --shape model --exe model.exe
python -I compare_cwru.py DATASETS/cwru model.exe results
python -I checks.py DATASETS model.exe model-half.exe results
python evaluate.py results
python figure.py results ../../../docs/diagnostics/artificial-damage.svg
```

Every single value is in [results](../../tools/research/bearing_model/results/). The recordings themselves are not in the repository.

## 7. Next

1. Record healthy target machines with the node and repeat section 2 on them. This gives the weakest damage the node would find on that machine.
2. Look at the Ottawa ball records for a pattern the rules could use, with the Ottawa trials split into tuning and test as before.
3. Use the artificial recordings as fixed test inputs for the C++ port of the diagnosis.
