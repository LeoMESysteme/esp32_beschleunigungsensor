# Bearing diagnosis demo

[Bearing diagnosis at a glance](bearing-diagnosis.md) · [Result format](../tools/research/order_analysis/contract.md) · [Live view](live-view.md) · [Interval mode and operating modes](firmware/intervallbetrieb-und-betriebsarten.md)

`tools/diagnosis-demo.html` shows bearing diagnosis results on a 3D model of a rolling bearing for demonstrations. It reads cycle results in the `bearing/1` format of the order analysis (package 1) and tints the component that the result names as suspect. It is a presentation tool. It computes no diagnosis of its own, and its cycles are simulated.

> **Status, 2026-12-25.** In `tools/` and on the [website](website.md), page "Bearing". The page does not read results of the node: the [bearing diagnosis on trial](firmware/bearing-core.md#on-the-node-the-diagnosis-in-the-background) sends binary cycle frames (`0xE7`), not `bearing/1`.

The page opens with a **guided tour** for visitors and keeps every tool in an **expert view**. It speaks German and English and can be embedded in a website page (see [Embedding on a website](#embedding-on-a-website)).

## Guided tour and expert view

The switch at the top right chooses the mode.

- **Guided tour** (default). Three steps beside the model, each with a short caption:
  1. **Healthy bearing.** One quiet cycle: no line stands out in the envelope order spectrum, nothing is tinted. The caption says that a quiet cycle alone does not prove a healthy bearing.
  2. **An outer-race fault grows.** The cycles play one by one (about 0.7 s each). The line at the outer-race order (3.6 for the default geometry) and its harmonics grow in the spectrum, the outer-race score climbs in a small chart towards the 16 dB threshold, and the outer ring turns red once the score passes it.
  3. **Verdict: outer race.** The tour runs on to the last cycle and shows the verdict strip, the suggested next step and one line of the [accuracy from the study](bearing-diagnosis.md#3-how-accurate-is-it) (0.02 g in simulation; on public lab recordings of damaged bearings most inner and outer race faults found with a speed signal, few ball or cage faults, and suspects on many healthy bearings; not yet tested on a real machine). The caption repeats that the node names the part, not the place.

  Next and Back move between steps, Pause or Continue holds the playback, Start again returns to step 1 and Expert view opens the same cycles with all tools. The tour spectrum uses one fixed linear scale over all its cycles, so the fault line visibly grows; it labels the fundamentals with the part names. The status line and the amber chip on the model mark the data as generated.
- **Expert view.** The toolbar (examples, file, demo, Web Serial), the transport strip, the spectrum with envelope or raw and log or linear scale, the history and the title block with cycle, components, detail and setup, as described below.

The tour data comes from `DiagnosisData.storySeries()`: the 24 cycles of the demo generator without a load zone, without the degraded and the invalid cycle, so the tour shows no position and no repaired gaps. It also returns the step ranges (healthy cycle 1; growth from the cycle before the score starts to rise to two cycles after the first suspect; verdict to the last cycle) and the largest envelope amplitude for the fixed scale. The demo in the expert view is unchanged.

## Language

German and English are built in; German is the default unless the browser prefers English. The **DE / EN** switch changes every label, caption, info card, status message, plot label and model label without reloading, and number formats follow the language (`1,00` or `1.00`). `?lang=de` or `?lang=en` fixes the start language. The German texts use Außenring, Innenring, Wälzkörper, Käfig, Ordnung, Hüllkurve and Kennwert; `DiagnosisData.nextStep(frame, "de")` gives the next step in German.

## Purpose

The node is planned to measure in intervals, take the shaft speed as an input and rate the bearing per measuring cycle ([interval mode, section 4](firmware/intervallbetrieb-und-betriebsarten.md)). The page makes one such cycle result readable at a glance:

- **3D model.** A ball bearing in a pillow block on its shaft, with the sensor node on the side of the housing. A quarter of housing, rings and cage above the shaft is cut away, so balls and cage are visible; cut faces are hatched as in a technical drawing. The model is built from the cycle's geometry (see [Setup from the data](#setup-from-the-data)), rebuilt smoothly when the geometry changes and framed to fit. It turns at the cycle's speed, 100 times slower: the cage at the FTF order, the balls spin.
- **Highlighting.** A suspect component is tinted red as a whole, including its cut face; the tint is stronger with higher confidence. Components below the sender's suspect rule are not tinted. The selected component gets one label with a leader line that ends at its edge; for the rolling elements it ends at the pitch circle and names all of them.
- **Details.** Click a part of the model or a row of the **Components** table. The detail field shows the fault frequency in Hz and as an order, the score in dB, the confidence and what the component's frequency can and cannot say.
- **Caution.** For a bearing whose orders are hard to tell apart, the cycle block of the expert view lists the warnings of `geometry_warnings()`, the same ones as on the [shell](firmware/bearing-core.md#caution-lines-of-a-bearing). They come from the geometry alone and say nothing about damage. The bundled examples use a bearing without such a warning; a file with a 6203 geometry (8 × 6.747 mm on 28.5 mm) shows four.
- **Order spectrum.** The envelope (or raw) order spectrum of the cycle with markers at BPFO, BPFI, BSF and FTF and their harmonics. Log or linear amplitude. Hover for order, Hz and amplitude.
- **History.** The score of every component over the loaded cycles. Red dots are suspect cycles, a cross is an invalid cycle and an amber tick is a degraded one. A valid cycle between two invalid ones is drawn as a dot. Click to jump to a cycle.
- **Setup.** The title block lists the bearing type, the derived bore, outside diameter and width, the shaft, housing and sensor node, each marked **assumed** where the value is not in the data.

## Open it

Double-click `tools/diagnosis-demo.html` or drag it into Chrome, Edge or Firefox. It works offline and needs no server. Keep it next to `tools/diagnosis-data.js` (parser and demo generator) and `tools/diagnosis-examples.js` (bundled examples).

- **Mouse:** drag to orbit, wheel to zoom, double-click to reset, click a part to select it.
- **Touch:** drag to orbit, pinch to zoom, tap a part.
- **Motion.** The model turns at the cycle's speed and the camera drifts gently around the front view. The first drag, zoom or key on the model stops the drift; **Reset view** starts it again. The pause button on the model (tour) or **Rotate** (expert view) stops both. With `prefers-reduced-motion` or `?motion=0` nothing moves: the tour jumps to the end of each step and tints appear at once. The model draws nothing while it is scrolled out of sight.
- **Keyboard:** every control is reachable with Tab and shows a focus ring. On the focused model, the arrow keys orbit, `+` and `-` zoom and `0` resets. In the tour, Left and Right change the step and Space pauses or continues. In the expert view, Tab to the component table, Enter selects a row, Up and Down move between rows. Left and Right step through cycles, Space plays or pauses, `[` and `]` load the previous or next example. Focus stays on its row when the cycle changes.
- **Info buttons:** the (i) next to a heading, cycle fact, component, detail row, toggle, badge or legend entry explains it, as on the setup and live pages. Hover or keyboard focus shows the card, a click keeps it open, Escape or a click outside closes it. Cards for assumed setup values say so.
- **Next step:** the verdict ends with one suggested next step (`DiagnosisData.nextStep`). It never calls a bearing healthy and never names a place on a part.
- **Print:** the browser's print command gives an A4 report of the current cycle: the view (as a snapshot with its labels), the spectrum and, if loaded, the history on page 1, the cycle, components, detail and setup on page 2. Controls and info buttons are left out.

## Data sources

All sources go through the same strict parser. A file or line that breaks the [contract](#format) is rejected and the page names the record or line, for example `Record 2: speed_rpm must be a positive number`. A replay with one bad cycle is rejected as a whole, so a display never mixes checked and unchecked data.

| Source | How | Status |
| --- | --- | --- |
| **Examples** | The **Examples** list: healthy, outer race, inner race, rolling elements, cage, a degraded outer-race cycle, an outer-race cycle with a load zone of 300° to 60° (through 0°) and an invalid cycle, or all eight as a replay. | Bundled from `tools/diagnosis-examples/*.json`; badge **Example (synthetic)** |
| **File** | **Open file** or drop a file on the page; the header badge reads **File**. One JSON object, a JSON array (replay) or one compact object per line (NDJSON, LF or CRLF). The transport strip steps, plays (0.6, 1.5 or 3 s per cycle) and seeks. | Works |
| **Web Serial** | **Connect** in Chrome or Edge, then pick the node's port. The page reads newline-delimited `bearing/1` objects at 115200 baud and sends nothing. Lines that are no `bearing/1` object, such as log text, are counted and skipped. A non-fatal read error, such as a buffer overrun, drops the partial line, is counted in the status and does not end the session. If the port sends binary data, which is the data port, the page closes it at once. | **Future interface.** Today's firmware sends no `bearing/1` lines. Checked only with a simulated port in the browser |
| **Demo** | **Demo** plays 24 generated cycles in which an outer-race defect grows. Cycle 10 is degraded (one repaired gap) and cycle 15 is invalid (abrupt speed change). The demo sets a load zone of 135° to 225°. | Marked **Simulated data**; config ID 0 |

There is no web server on the ESP32 and none is planned for this page.

### Format

The format is defined by package 1 in the [contract](../tools/research/order_analysis/contract.md); its examples are copied to `tools/diagnosis-examples/`. In short:

- One UTF-8 JSON object per cycle with `schema` `"bearing/1"`, `cycle_number`, `config_id`, `speed_rpm`, `geometry`, `quality`, `components` (BPFO, BPFI, BSF, FTF) and `spectrum` (envelope and raw amplitudes in g from DC, `step` in orders).
- `quality.state` is `ok`, `degraded` (isolated repaired gaps) or `invalid`. An invalid cycle carries a reason and `null` for speed, spectrum and every measured component value; geometry and orders stay.
- `confidence` is heuristic evidence from 0 to 1, not a probability.
- `load_zone_deg` is optional: `[start, end]` in fixed housing degrees, both in `[0, 360)`. `start > end` means the zone wraps through 0°, for example `[300, 60]` spans 120°; `start == end` is invalid.

The parser also checks what follows from the contract: component keys other than BPFO, BPFI, BSF and FTF are rejected, orders must match the geometry (the sender rounds them to six decimals), `hz` must equal order × speed / 60 within `max(1e-3 × hz, 0.01 Hz)` (a node may round `hz` to two decimals at odd speeds, but a wrong order is still caught), an ok cycle has no repaired gaps and a degraded cycle has at least one.

After changing the example JSON files, regenerate the bundle with `node tools/diagnosis-examples/bundle.mjs`. The tests fail while the bundle is out of date.

## Honesty rules

The page shows what the result says and nothing more.

- **Component, not location.** The result names a component. The tint covers the whole component and never marks a spot on it; the label's leader line ends at the component's edge, not at a point on it.
- **Inner race.** A defect on the inner ring turns with the shaft. The page shows no position for it.
- **Rolling elements.** All balls are tinted, because the result cannot tell which one is affected.
- **Outer race and load zone.** Only when the cycle carries `load_zone_deg` does the model mark that range on the outer ring and on the housing face, with both boundary angles. It is red while the outer race is suspect and gray otherwise. The text calls it an input, not a measured position, and the outer-race label is not anchored in the zone where possible: it moves to the other cut face (90°) when the zone covers 0° but not 90°. Only a zone that covers both cut faces leaves it at 0°. Without a load zone no position is shown.
- **Invalid cycles.** The page shows the reason, tints nothing, stops the model (the speed is unknown) and says that no diagnosis is not the same as healthy.
- **Degraded cycles.** A badge in the header and a note in the verdict name the repaired gaps.
- **No suspect.** The verdict says "No suspect component in this cycle", not "healthy".
- **Demo data** carries the amber **Simulated data** badge; the tour also shows an amber chip on the model, and the footer says on every view that the page is a demonstration with simulated data and that the diagnosis was tested in simulations and on public recordings of damaged bearings from lab test rigs, not yet on a real machine.
- **Tour captions** claim no more than [section 3 of the bearing diagnosis page](bearing-diagnosis.md#3-how-accurate-is-it): simulation results and the public lab recordings ([real-bearing test](research/real-bearing-data.md)), no real machine measured, the part and not the place.

## Limits and assumptions

- **Angle reference (assumption).** The contract fixes no zero or direction for housing degrees. The page draws 0° at the top, counting clockwise as seen from the front of the model (the shaft end with the key), and turns the shaft clockwise. The sensor node sits at 270°. Package 1 or the configuration must fix the real reference before field use.
- **Model.** Bearing proportions are derived, not measured (see below). Speed is slowed down 100 times for viewing.
- **Scoring rule.** `scoreComponents` in `tools/diagnosis-data.js` mirrors the rules under "Scoring rules" in package 1's contract and `indicators()` in `analysis.py`. It follows the package R revision of 2026-12-20 for other geometries (shaft comb, outer race and harmonic sideband heads); `tests/test_diagnosis_data.mjs` checks it against `rule_cases.json` from the Python study. The function is self-contained, so a rule change touches only it and the bundled examples:
  - Grid: `rev = floor(1/step + 0.5)` and order `i / rev`, with the contract's exact comparisons. A contrast with no floor bin uses a floor of 1e-8.
  - Contrast of an order: the largest line within `max(2.5 %, 0.65/rev)` against the median of the lines up to 1.5 orders around it.
  - BSF takes the larger contrast of 1× and 2× BSF; `order` and `hz` stay at 1×, and both lines are carriers.
  - Three pattern rules, in this order, each with ratio 0.5 and ±2/rev windows: comb with a measured spacing (a line at a whole multiple `k = floor(at / s + 0.5) ≥ 2` of a lower component's spacing), sideband ownership with BPFI (shaft spacing) and BSF (cage spacing) as heads, and BSF owning FTF through cage sidebands unless the cage has a comb of its own.
  - Owners can form chains. A component without owner takes the largest raw score among itself and every component whose chain of owners ends at it. An owned component keeps its raw `score_db` but gets `suspect` false and confidence 0; the detail field then says that the sender credits the line to another component's pattern (`bearing/1` does not say which).
  - Suspect from 16 dB; confidence (score − 10 dB) / 16 dB, × 0.75 in a degraded cycle.

  The test "JS scoring reproduces all examples exactly" checks all eight examples with the tolerance of package 1's `test_contract.py`: the same `suspect`, and `score_db` and `confidence` within 0.001. A second test checks an owner chain (BPFO → FTF → BSF). The demo only shapes a growing outer-race defect and is scored with the same function; it is not tuned to the rule. The page itself only displays the values it receives and marks a component as suspect only from `suspect`, never from `score_db`.
- **Web Serial** is untested with a node, because the firmware does not send `bearing/1`. It needs a desktop browser with Web Serial, such as Chrome or Edge; examples, files and the demo work without it.
- **WebGL.** Without WebGL, or when a shader fails to compile or the WebGL context is lost, the page shows a clickable 2D front view instead of the 3D model; the table, spectrum and history work as usual. `diagnosis-demo.html?webgl=0` forces this view.
- **Reduced motion.** With the system setting *reduce motion* the model does not turn, geometry changes switch at once instead of morphing, and nothing animates; **Rotate** turns rotation on by hand in 3D and 2D.
- **Rendering cost.** The 3D view draws only when something changes (camera, rotation, morph, selection), caps the device pixel ratio at 2 and allocates nothing per frame. Measured in headless Edge with SwiftShader (software rendering, no GPU) about 16,400 triangles and 3.9–6.0 ms per frame for the 9-ball examples (run-to-run spread; cutting the balls changed no triangle count and no measurable time), 23,100 triangles and 6.3 ms for a 13-ball angular-contact bearing, at 933 × 345 CSS pixels (`diagnosisDemo.scene.bench(120)` in the console).
- **Size.** A serial session keeps the newest 2,000 cycles; files are limited to 64 MB.

## Setup from the data

`bearing/1` carries only `geometry`: ball count, ball diameter, pitch diameter and contact angle, plus `speed_rpm` and the optional load zone. `DiagnosisData.bearingSetup(geometry)` derives the rest. The page marks every derived value as **assumed**.

| Part | Derived from | Rule |
| --- | --- | --- |
| Bearing type | contact angle | Below 5°: deep-groove (symmetric shoulders). From 5°: angular-contact (one high and one low shoulder per ring, dash-dot contact line at the contact angle). |
| Cage | ball and pitch diameter | Machined brass band (assumed) of 0.4 ball diameters radial thickness with one round pocket per ball; brass keeps it apart from the steel rings. The cut shows its hatched section and the pockets. |
| Rings | ball diameter, pitch diameter | Rules of thumb fitted to the 6205 of dimension series 02, not ISO formulas: section height ≈ ball / 0.6, wall under the raceway ≈ ball / 3, width ≈ 1.13 × section height. Groove radius 1.035 × ball radius. With very few large balls the inner wall shrinks so the bore never inverts. A 6205 geometry (9 × 7.94 mm on 38.5 mm) gives about 25 × 52 × 15 mm (catalogue 6205: 25 × 52 × 15). |
| Shaft | bore | Same diameter; a short stub in front with a key, longer behind the housing. |
| Housing | outside diameter, width | One-piece cast pillow block whose outline follows a UCP205 housing (a real UCP205 holds a UC205 insert bearing with a wide inner ring and set screws; only the housing outline is borrowed here): rim, tapered pedestal, foot with two studs, washers and hexagon nuts. Bolt diameter 0.19 × outside diameter (M10 at 52 mm), nut across flats 1.6 d, height 0.8 d, zinc-coloured so they stay quiet. Catalogue bolt sizes for UCP205 housings differ between makers; this was not checked against a datasheet. |
| Sensor node | fixed | 46 × 30 × 22 mm enclosure on a spot-faced pad at 270°, horizontal radial measuring axis. Drawn smaller when the bearing's outside diameter is below about 29 mm, so it does not hide the housing. |

Balls sit in the raceway grooves (groove radius 1.035 × ball radius) and are shaded where they touch a raceway; raceways and cage pockets darken next to each ball. Balls are cut by the same two planes as rings and cage, in the fragment shader, and show a flat light cut face; a rolling ball splits where it crosses a plane and never pops in or out. This departs from ISO 128, where balls stay whole, because a ball that appears and vanishes during the animation is more distracting than a cut ball.

All sizes scale with the geometry, so a 10 mm pitch and a 300 mm pitch both give a coherent assembly. Drawing conventions follow ISO 128: shaft, key and bolts are not sectioned; rings, cage and housing show hatched cut faces.

### Proposed optional fields for package 1

The data does not say which bearing, shaft or housing is installed, or where the node sits. These optional fields would replace assumptions with facts; the page would read them if present:

- `designation` (for example `"6205-2RS"`) and, if known, `bore_mm`, `outside_mm`, `width_mm`.
- `shaft_mm` when it differs from the bore (adapter sleeve).
- `housing` (for example `"pillow_block"`, `"flange"`, `"machine_frame"`).
- `sensor_angle_deg` and `sensor_axis` (`"radial"`, `"axial"`) in the same housing degrees as `load_zone_deg`.
- The housing-degree zero and direction, so that `load_zone_deg` and the node position can be drawn as installed.

## Test

```sh
node --test tests/test_diagnosis_data.mjs
```

`node --test "tests/*.mjs"` runs all browser-tool tests, but glob patterns need Node 21 or newer.

The tests cover the parser (single object, pretty-printed array, NDJSON with CRLF and BOM, rejected malformed input, invalid and degraded states, load zone checks including zones through 0°, `hz` rounding), the serial line reader, the demo generator with other geometries, the tour series (step order, threshold crossing inside step 2, only the outer race suspect, clean data, fixed scale, deterministic), the geometry warnings against 409 bearings of the Python study, the scoring rule against the package 1 examples, the next step in English and German, the derived setup (6205 proportions, type from the contact angle, ordered dimensions for any geometry the parser accepts), the example bundle, that the page loads nothing from the network and that it offers both languages and the embed mode.

## URL parameters

| Parameter | Effect |
| --- | --- |
| `?lang=de`, `?lang=en` | Start language. Default: German unless the browser prefers English. |
| `?mode=expert` | Start in the expert view instead of the tour. |
| `?step=1`, `2`, `3` | Start the tour at that step. |
| `?embed=1` | Website mode: no page frame, no file opening, drag and drop, Web Serial, keyboard help or documentation link; reports its height to the host page. |
| `?example=BPFO` | Load an example (any example name, or `*` for all) in the expert view. |
| `?demo=1` | Play the demo in the expert view. |
| `?webgl=0` | Use the 2D front view instead of WebGL. |
| `?motion=0` | No rotation, camera drift or playback animation, as with `prefers-reduced-motion`. |

Parameters combine, for example `?embed=1&lang=en&step=2`.

## Embedding on a website

The page is one HTML file with two scripts beside it. Copy `tools/diagnosis-demo.html`, `tools/diagnosis-data.js` and `tools/diagnosis-examples.js` into one folder on the web server; nothing else is loaded, no fonts, no CDN, no cookies, no storage. Embed it with an iframe and `?embed=1`:

```html
<iframe id="bearing-demo"
        src="/demo/diagnosis-demo.html?embed=1&lang=de"
        title="Lagerdiagnose: interaktive Demonstration mit simulierten Daten"
        style="width: 100%; height: 1180px; border: 0; display: block;"
        loading="lazy"></iframe>
<script>
  // Optional: the page reports its content height, so the iframe needs no scroll bar.
  addEventListener("message", (e) => {
    const f = document.getElementById("bearing-demo");
    if (e.source === f.contentWindow && e.data && e.data.type === "diagnosis-demo:height") {
      f.style.height = e.data.height + "px";
    }
  });
</script>
```

- The layout follows the iframe width, not the window: from 360 px (one column: model, steps, caption, plots, verdict) to wide screens (model beside the tour). It never assumes the window size.
- The height message is `{ type: "diagnosis-demo:height", height }` and carries nothing else. Without the script, a fixed height of about 1,200 px (desktop) or 1,700 px (phone) shows the whole tour; the expert view is longer and scrolls inside the iframe.
- In embed mode the expert view stays available for interested visitors, but without file opening, Web Serial and the documentation link.
- `prefers-reduced-motion` of the visitor's system applies inside the iframe as well.
