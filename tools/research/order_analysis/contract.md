# Bearing projection v1

A UTF-8 JSON object per cycle, an array for replay, or one compact object per line for serial. This is a proposed decoded projection of cycle.Result, including a new bearing extension. It is not the binary 0xE7 frame. Example with abbreviated linear spectra:

```json
{"schema":"bearing/1","cycle_number":1,"config_id":1,"speed_rpm":1500,"geometry":{"balls":9,"ball_mm":8,"pitch_mm":40,"angle_deg":0},"quality":{"state":"ok","reason":"","repaired":0},"components":{"BPFO":{"order":3.6,"hz":90,"score_db":23,"confidence":0.8,"suspect":true},"BPFI":{"order":5.4,"hz":135,"score_db":6,"confidence":0,"suspect":false},"BSF":{"order":2.4,"hz":60,"score_db":7,"confidence":0,"suspect":false},"FTF":{"order":0.4,"hz":10,"score_db":4,"confidence":0,"suspect":false}},"spectrum":{"step":0.1,"envelope_g":[0,0.01,0.02],"raw_g":[0,0.001,0.004]}}
```

All fields above are required. state is ok, degraded (isolated repaired gaps) or invalid. Invalid cycles have a reason, null speed_rpm, null spectrum, null hz, score_db, confidence and suspect for each component. Geometry and orders remain known. Other cycles require positive speed, equal finite non-negative amplitude arrays from DC with positive step in orders, Hz at mean speed, finite dB contrast, confidence in [0,1] (heuristic evidence, no probability), boolean suspect. cycle_number and config_id are uint32. Replay is decoded cycle data, not raw accelerometer samples.

## Optional load zone

`load_zone_deg` is an optional **top-level** field, beside `geometry`:

```json
{"schema":"bearing/1","cycle_number":8,"config_id":1,"geometry":{"balls":9,"ball_mm":8,"pitch_mm":40,"angle_deg":0},"load_zone_deg":[300,60],"quality":{"state":"ok","reason":"","repaired":0}}
```

- `[start, end]` in fixed housing degrees, both in [0, 360).
- `start > end` means the zone wraps through 0°: `[300, 60]` covers 300° to 360° and 0° to 60°.
- `start == end` is invalid.
- The value comes from the installation settings and is passed through. The analysis does not use it.
- **Open:** where 0° lies on the housing and in which direction the angle counts. The installation configuration must define both.
- Without this field never imply a location.

The abbreviated example above omits the remaining required fields. [load_zone.json](examples/load_zone.json) is complete.

## Scoring rules

Scores are heuristic. They rank evidence and are not probabilities. A reader that shows results needs only `suspect`, `confidence` and `score_db`. A reader that recomputes them from `spectrum.envelope_g` needs every rule below.

- **Reference:** `indicators()` in [analysis.py](analysis.py).
- **Golden test:** [test_contract.py](test_contract.py) holds a second implementation in plain Python, written from this section. It reproduces every example file exactly and agrees with `analysis.py` on cases where each rule decides. A port passes when it gives the same `suspect` for every example and `score_db` and `confidence` within 0.001.
- **Scope:** the rules were set and tested on the default geometry only. [Known gaps](../../../docs/firmware/order-analysis-design.md#39-other-geometries-and-patterns-the-rules-do-not-cover)

### Numbers

- All values are IEEE 754 doubles. Evaluate every expression below as written, in the given order of operations. Comparisons are exact, with no added tolerance.
- `E[i]` is `spectrum.envelope_g[i]` for `i = 0 … N−1`.
- `rev = floor(1/step + 0.5)`: the whole number of revolutions.
- `order(i) = i / rev`. Do not use `i * step`.
- `w = 2 / rev` is the window of the pattern rules.
- `ratio = 0.5`.
- `round(x) = floor(x + 0.5)` wherever a whole number is needed.

### Line

`line(centre, half)` returns an amplitude and an order:

- Take all bins `i` with `|order(i) − centre| <= half`.
- If `centre <= 0.1` or no bin qualifies, return amplitude 0 and order `centre`.
- Otherwise return `E[i]` and `order(i)` of the largest `E[i]`. On a tie the lowest `i` wins.

### Contrast of an order `o`

1. `half = max(0.025·o, 0.65/rev)`. `(peak, at) = line(o, half)`.
2. The floor bins are all `i` with `d > half + w`, `d < half + 1.5` and `order(i) > 0.1`, where `d = |order(i) − o|`.
3. `floor` is the median of `E` over these bins, but at least 1e-8. With an even count the median is the sum of the two middle values divided by 2. With no bin it is 1e-8.
4. `score = 20·log10(max(peak, floor) / floor)`.

### Per component

- Components are always visited in the order BPFO, BPFI, BSF, FTF.
- `c.order` is the `order` field of the component: the 1× order, also for BSF.
- BPFO, BPFI and FTF: `c.at`, `c.peak` and `c.score` are the contrast of `c.order`.
- BSF: compute the contrast at `c.order` and at `2·c.order`. Keep both lines as *carriers* `(at, peak)`, the 1× carrier first. BSF takes `at`, `peak` and `score` of the 2× contrast only when its score is strictly larger. On an equal score 1× stays.
- These are the *raw* scores. All conditions below use raw scores.

### Comb spacing of a component `f`

1. `(first, s) = line(f.order, 0.1·f.order)`.
2. For `m` in 2, 4, 8: `(peak, at) = line(m·s, w)`. If `peak < ratio·first`, stop. Otherwise `s = at / m`.
3. The comb lines are `first`, the amplitude of `line(2·s, w)` and the amplitude of `line(3·s, w)`.

### Patterns

A component can belong to the pattern of another one, its *owner*. The three rules run in this order and add to one table of owners.

**1. Comb.** For every component `c` with `c.score >= 10`, try every other component `f` in rising `f.order` (on equal orders in component order) and stop at the first owner:

- Skip `f` unless `f.order < c.order`. This compares the 1× orders, also when BSF was scored at 2×. Whether `f` has an owner itself does not matter.
- `k = round(c.at / s)` with the spacing `s` of `f`. Skip unless `k >= 2` and `|c.at − k·s| <= w`.
- Skip if the smallest of the three comb lines of `f` is below `ratio·c.peak`.
- If the amplitudes of `line(c.at − s, w)` and `line(c.at + s, w)` are both `>= ratio·c.peak`, `f` owns `c`.

**2. Sideband.** Heads, in this order:

| Head | Step | Carriers |
| --- | --- | --- |
| BPFI | 1 | `(BPFI.at, BPFI.peak)` |
| BSF | the comb spacing `s` of FTF | the two BSF carriers |

For every component `c` with `c.score >= 16`, and for each head in turn:

- Skip the head if `c` has an owner by now, if the head is `c`, if the head has an owner by now, or if `head.score < 10`.
- For each carrier `(at, peak)` and each `n` in −4, −3, −2, −1, 1, 2, 3, 4: the head owns `c` if all three hold:
  - `peak >= ratio·c.peak`
  - `|c.at − (at + n·step)| <= w`
  - the amplitude of `line(at − n·step, w)` is `>= ratio·c.peak`

**3. Modulation.** BSF owns FTF if all of these hold:

- `FTF.score >= 16`, `BSF.score >= 10`, and neither has an owner.
- For at least one BSF carrier `(at, peak)` with `peak >= ratio·BSF.peak`, the amplitudes of `line(at − s, w)` and `line(at + s, w)` are both `>= ratio/2·peak`. `s` is the comb spacing of FTF.
- The smaller of the second and third comb line of FTF is below `0.7 ×` the first.

### Result

- **Chains.** An owner can have an owner. The *top* of a component is found by following owners until a component without owner is reached. The rules cannot form a loop.
- **Final score.** A component without owner takes the largest raw score among itself and all components whose top it is. A component with an owner keeps its raw score.
- `suspect` is true when the component has no owner and its final score, not rounded, is `>= 16`.
- `confidence = min(1, max(0, (final − 10) / 16))`, times 0.75 when `quality.repaired > 0`, and 0 with an owner.
- `score_db` and `confidence` are written with 3 decimals, rounded to the nearest value.
- Show a component as suspect only from `suspect`. A component with an owner can have a high `score_db`.

### Consequences

- The cage has a wider tolerance than the other components: its spacing is searched within ±10 %, and a cage comb found through another component's line raises the cage score even when the cage line itself is outside ±2.5 %.
- A rolling element fault inside a narrow load zone can look like a cage comb and is then reported as cage.
- Two real faults whose lines fit one pattern are reported as one.
- Not covered: harmonics of fault lines and their sidebands, an outer race fault modulated at the shaft order, and combs at whole shaft orders. On geometries where such a line falls on a bearing order the result is wrong. A rule revision is planned before this section is final.

## Notes for readers of the format

- **Order of the keys** in `components` is BPFO, BPFI, BSF, FTF: outer race, inner race, rolling element, cage.
- **Orders** are rounded to six decimals.
- **Spectra in the examples** are rounded to nine decimals, and their indicators are computed from the rounded envelope spectrum. Results from `analyse()` use the full precision.
- **Examples.** [healthy](examples/healthy.json), [BPFO](examples/BPFO.json), [BPFI](examples/BPFI.json), [BSF](examples/BSF.json), [FTF](examples/FTF.json), [degraded](examples/degraded.json) (outer race fault with one repaired pulse), [load_zone](examples/load_zone.json) (outer race fault with a load zone) and [invalid](examples/invalid.json). `python study.py --only examples` writes them. `test_analysis.py` checks their structure and that they are current. `test_contract.py` recomputes their indicators from `envelope_g` and `step`.
- **Proposal for a later `bearing/2`:** an optional `comb_of` or `owner` field per component, so a display can say "part of the cage comb" instead of only clearing the suspect. Not part of `bearing/1`.

[Design note](../../../docs/firmware/order-analysis-design.md) · [Inputs and synthetic model](inputs.md)
