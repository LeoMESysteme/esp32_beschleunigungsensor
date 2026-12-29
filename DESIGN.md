---
name: IIS3DWB Live
description: A single engineering drawing sheet for checking and reading a full-rate IIS3DWB vibration stream at the bench.
colors:
  desk: "#e4e6e1"
  sheet: "#ffffff"
  ink: "#15191e"
  ink-2: "#48505a"
  ink-3: "#646c76"
  rule-soft: "#dadcd6"
  hover: "#f0f1ed"
  axis-x: "#f47230"
  axis-y: "#00b894"
  axis-z: "#257de0"
  good: "#1f7a3a"
  warn: "#9a5b00"
  bad: "#c92a2a"
  focus: "#257de0"
  sepia-grid: "#967c54"
  ink-pressed: "#2c333b"
  lamp-idle: "#a5aaa2"
  record-tint: "#fff5f5"
  signal-3v3: "#08776c"
  signal-gnd: "#36485e"
  signal-cs: "#7654a6"
  signal-sck: "#a65312"
  signal-mosi: "#205fba"
  signal-miso: "#a73755"
  signal-int1: "#627383"
  mark: "rgba(37, 125, 224, 0.09)"
  scrollbar-thumb: "#b9bdb6"
typography:
  title:
    fontFamily: "Segoe UI Variable Text, Segoe UI, system-ui, -apple-system, Helvetica Neue, Arial, sans-serif"
    fontSize: "17px"
    fontWeight: 650
    lineHeight: 1.2
    letterSpacing: "-0.01em"
    fontFeature: "tnum"
  readout:
    fontFamily: "Segoe UI Variable Text, Segoe UI, system-ui, -apple-system, Helvetica Neue, Arial, sans-serif"
    fontSize: "17px"
    fontWeight: 600
    letterSpacing: "-0.01em"
    fontFeature: "tnum"
  panel-title:
    fontFamily: "Segoe UI Variable Text, Segoe UI, system-ui, -apple-system, Helvetica Neue, Arial, sans-serif"
    fontSize: "13px"
    fontWeight: 650
    fontFeature: "tnum"
  body:
    fontFamily: "Segoe UI Variable Text, Segoe UI, system-ui, -apple-system, Helvetica Neue, Arial, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.4
    fontFeature: "tnum"
  value:
    fontFamily: "Segoe UI Variable Text, Segoe UI, system-ui, -apple-system, Helvetica Neue, Arial, sans-serif"
    fontSize: "13px"
    fontWeight: 600
    fontFeature: "tnum"
  label:
    fontFamily: "Segoe UI Variable Text, Segoe UI, system-ui, -apple-system, Helvetica Neue, Arial, sans-serif"
    fontSize: "12px"
    fontWeight: 400
    fontFeature: "tnum"
  plot-tick:
    fontFamily: "Segoe UI Variable Text, Segoe UI, system-ui, sans-serif"
    fontSize: "11px"
    fontWeight: 400
  plot-annotation:
    fontFamily: "Segoe UI Variable Text, Segoe UI, system-ui, sans-serif"
    fontSize: "12px"
    fontWeight: 600
  step-heading:
    fontFamily: "Segoe UI Variable Text, Segoe UI, system-ui, -apple-system, Helvetica Neue, Arial, sans-serif"
    fontSize: "21px"
    fontWeight: 650
    lineHeight: 1.2
    letterSpacing: "-0.012em"
    fontFeature: "tnum"
  narration:
    fontFamily: "Segoe UI Variable Text, Segoe UI, system-ui, -apple-system, Helvetica Neue, Arial, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.55
    fontFeature: "tnum"
  source:
    fontFamily: "Cascadia Mono, Consolas, ui-monospace, monospace"
    fontSize: "12.5px"
    fontWeight: 400
    lineHeight: 1.6
rounded:
  none: "0px"
  sm: "3px"
  lamp: "50%"
  scrollbar: "6px"
spacing:
  page: "12px"
  field-x: "12px"
  cell-x: "10px"
  gap-sm: "8px"
  gap-md: "14px"
  gap-lg: "20px"
components:
  button:
    backgroundColor: "{colors.sheet}"
    textColor: "{colors.ink}"
    typography: "{typography.value}"
    rounded: "{rounded.sm}"
    padding: "0 12px"
    height: "32px"
  button-hover:
    backgroundColor: "{colors.hover}"
  button-active:
    backgroundColor: "{colors.desk}"
  button-primary:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.sheet}"
    rounded: "{rounded.sm}"
    padding: "0 12px"
    height: "32px"
  button-primary-hover:
    backgroundColor: "{colors.ink-pressed}"
  button-record-armed:
    backgroundColor: "{colors.record-tint}"
    textColor: "{colors.bad}"
    rounded: "{rounded.sm}"
  button-compact:
    backgroundColor: "{colors.sheet}"
    textColor: "{colors.ink}"
    rounded: "{rounded.sm}"
    padding: "0 9px"
    height: "24px"
  segment:
    backgroundColor: "{colors.sheet}"
    textColor: "{colors.ink-2}"
    typography: "{typography.label}"
    rounded: "{rounded.sm}"
    padding: "0 9px"
    height: "24px"
  segment-pressed:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.sheet}"
  badge-simulated:
    backgroundColor: "{colors.sheet}"
    textColor: "{colors.warn}"
    rounded: "{rounded.sm}"
    padding: "2px 7px"
  tooltip:
    backgroundColor: "{colors.sheet}"
    textColor: "{colors.ink}"
    rounded: "{rounded.sm}"
    padding: "7px 9px"
  title-block-cell:
    backgroundColor: "{colors.sheet}"
    textColor: "{colors.ink}"
    typography: "{typography.value}"
    rounded: "{rounded.none}"
    padding: "5px 10px 6px"
  callout:
    backgroundColor: "{colors.sheet}"
    textColor: "{colors.ink}"
    typography: "{typography.source}"
    rounded: "{rounded.sm}"
  byte-packet:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.sheet}"
    rounded: "{rounded.sm}"
    height: "18px"
  timeline-tick:
    backgroundColor: "{colors.sheet}"
    rounded: "{rounded.none}"
    height: "14px"
  timeline-tick-done:
    backgroundColor: "{colors.ink-3}"
  timeline-tick-current:
    backgroundColor: "{colors.sheet}"
    textColor: "{colors.ink}"
---

# Design System: IIS3DWB Live

## Overview

**Creative North Star: "The Drawing Sheet"**

The live view is one engineering drawing sheet laid on a desk, not a dashboard of cards. A single white sheet, framed in ink, is partitioned by ink rules into fields: the orientation view, the title block (Schriftfeld) that carries every number, and three stacked plot fields on the right. Nothing floats, nothing is a card; every region is a field of the same sheet, bounded by the same lines.

Plots are drawn on graph paper. The grids are sepia, aligned to the data (decade lines on log axes, semi-log paper for the log spectrum), and the waterfall shades in a sepia density ramp so that it reads as the same paper getting darker with energy. Color is reserved for meaning: the three axis colors, the three status colors, and ink. The page is light-only, built for daylight at a desk monitor over long bring-up sessions, and it uses the operating system's UI sans with tabular numerals because the page must run offline with no fonts to fetch.

Depth is almost absent. The sheet sits on the desk with a faint ambient shadow, and the only other lift is the hover tooltip. Hierarchy comes from rule weight (1.5px ink for the frame and major field boundaries, 1px ink for sub-fields, 1px soft rule inside a field) and from type weight, not from surfaces.

**Key Characteristics:**
- One framed white sheet on a pale gray desk; fields divided by ink rules, never cards.
- Sepia graph-paper grids aligned to the data, and a sepia density ramp for the waterfall.
- Axis colors X orange, Y aqua, Z blue, always paired with the letter X/Y/Z.
- System UI sans, tabular numerals everywhere, weights 400 to 650, no display tier.
- Ink buttons with a 3px corner; ink-filled state for primary and pressed segments.
- Light theme only.

The [firmware tour](tools/firmware-tour.template.html) carries the same sheet into an assembly drawing. The bench is drawn in ink on the graph paper, and code is an annotation pinned to the part it moves: a leader runs from the lit wire to a callout that holds the exact source lines. Signal hues join axis and status hues as a third kind of meaning. Monospace appears for source only.

- Bench parts in ink outline on sepia paper; parts not in play fade, their labels do not.
- Signal hues (3V3, GND, CS, SCK, MOSI, MISO, INT1) always printed beside the signal name.
- A 1px ink leader with one bend at most, ending in a ring and dot on its target.
- Cascadia Mono for source listings and device log text only.

## Colors

A near-neutral paper-and-ink palette with three categorical axis hues and three status hues; sepia is the only tint of the paper itself.

### Primary
- **Drafting Ink** (`ink`): the frame, every field rule, primary button fill, pressed segment fill, plot axes, peak markers and the strongest text. It is the system's one structural color.

### Secondary
- **Axis Orange** (`axis-x`): X traces, X swatches, X arrow of the 3D gizmo.
- **Axis Aqua** (`axis-y`): Y traces, Y swatches, Y gizmo arrow. Sits below 3:1 against white, so it never carries meaning alone.
- **Axis Blue** (`axis-z`): Z traces, Z swatches, Z gizmo arrow. Shares its value with `focus`.

### Signal colours
The bench wires use the colours of the wiring diagrams, from `scripts/generate_wiring_diagrams.py`. Each hue means one signal. All pass 4.5:1 on white.
- **Supply Teal** (`signal-3v3`): the 3V3 wire to VDD and VDDIO.
- **Ground Slate** (`signal-gnd`): the GND wire.
- **Select Violet** (`signal-cs`): the CS wire.
- **Clock Rust** (`signal-sck`): the SCK wire.
- **Out Blue** (`signal-mosi`): the MOSI wire.
- **In Rose** (`signal-miso`): the MISO wire.
- **Interrupt Slate** (`signal-int1`): the INT1 wire, and the FIFO watermark mark and its label in the title block, because the watermark is what raises INT1.

USB and UART are not hued. The USB cable is a 7px Ink Gray stroke that turns ink when active; the UART line is a 1.6px dashed Pencil Gray stroke.

### Tertiary
- **Graph-Paper Sepia** (`sepia-grid`): all plot grids, drawn as `rgba(150,124,84,a)` with alpha 0.1 for minor lines, 0.3 for major lines, 0.55 for the zero line of each signal lane. The 3D floor grid uses the same family as solid colors (major #8c734f every 25th line, minor #ccbda3).
- **Waterfall density ramp** (sidecar `colorMeta.sepia-grid.tonalRamp`): six stops from white through pale parchment, tan, umber and dark brown to near-black, at 0, 0.22, 0.45, 0.70, 0.88, 1.0.

### Neutral
- **Desk Gray** (`desk`): the page background around the sheet, scrollbar track border, active (pressed) button fill.
- **Sheet White** (`sheet`): the sheet, all fields, plots, buttons at rest, tooltip.
- **Ink Gray** (`ink-2`): secondary text: subtitle, status text, legends, unpressed segment text, empty-state hints.
- **Pencil Gray** (`ink-3`): labels: `dt` labels, column headers, units, tick labels on every canvas, footer.
- **Soft Rule** (`rule-soft`): rules inside a field, quiet-button border, unpressed segment border, header separator.
- **Hover Wash** (`hover`): hover fill for buttons and segments.
- **Status green / amber / red** (`good`, `warn`, `bad`): status lamp, OK and failing values in the title block, the simulated-data badge (amber), the armed record button (red on `record-tint`).
- **Change Mark** (`mark`): Focus Blue at 9% alpha. It backs the highlighted lines in a source listing and any title-block value that changed in the current step.
- **Scrollbar Thumb** (`scrollbar-thumb`): the thumb of every scrollbar, on both pages. Browser chrome only.

### Named Rules
**The Paired Axis Rule.** An axis color never appears without its letter. Every trace, swatch, legend entry, lane and gizmo arrow carries X, Y or Z beside it, because aqua fails 3:1 on white.

**The Sepia Paper Rule.** Grids, zero lines and density shading are sepia; ink is for the frame, axes and markers. A grid line drawn in ink or gray reads as structure and breaks the paper.

**The Meaning-Only Color Rule.** Hue appears only for axis identity or status. Everything else is ink, gray or sepia.

**The Paired Signal Rule.** On a bench drawing, a signal hue is a third meaning beside axis and status, and it never appears without its name. Every wire carries its signal name in ink next to it, and the watermark mark carries "INT1". A signal hue is never reused for anything but its signal.

## Typography

**Body Font:** Segoe UI Variable Text (with Segoe UI, system-ui, -apple-system, Helvetica Neue, Arial, sans-serif)
**Label/Mono Font:** Cascadia Mono (with Consolas, ui-monospace, monospace), for source listings, inline code and device log text only. Numbers use the body face with tabular figures.

**Character:** The operating system's own UI sans, set compact and tabular, the way values are lettered into a title block. No webfonts: the page is a single offline file.

### Hierarchy
- **Title** (650, 17px, 1.2, -0.01em): the sheet identity in the header, once.
- **Readout** (600, 17px, -0.01em): roll, pitch and static |a| under the 3D view.
- **Panel title** (650, 13px): field headings (Orientation, Spectrum, Waterfall, Signal), followed by a unit line in Pencil Gray.
- **Body** (400, 14px, 1.4): base text.
- **Value** (600, 13px; buttons 500, 13px): title-block values and button labels. Axis-letter cells are 650.
- **Label** (400, 12px): `dt` labels, column headers (500), units, legend, segments (500), tooltip.
- **Plot tick** (400, 11px) and **plot annotation** (600, 12px): canvas text; annotations get a 3 to 4px white halo stroke so they stay legible over traces.
- **Step heading** (650, 21px, 1.2, -0.012em, balanced wrap): the title of the current step at the top of the tour's title block, once. It is the largest type on the sheet.
- **Narration** (400, 14px, 1.55, Ink Gray, 62ch at most): the step text under the step heading. Function names in it are set as inline code.
- **Source** (Cascadia Mono 400, 12.5px, 1.6): source listings and inline code. Log output uses the same face at 12px, 1.5. Keywords are 700, comments Pencil Gray italic, strings Ink Gray. There are no syntax hues.

### Named Rules
**The Tabular Rule.** `font-variant-numeric: tabular-nums` is set on the body and inherited everywhere, so live numbers never jitter.

**The Source-Only Mono Rule.** Cascadia Mono sets source code and device log text and nothing else. Labels, values, pins and file names in headers stay in the UI sans.

## Layout

A full-viewport sheet (`100vh - 24px`, minimum 640px) inset 12px from the desk. The sheet is a two-row grid: header, then main. Main is two columns: a left column of 340 to 392px (orientation field over the title block) and a flexible right column of three stacked plot fields at 1.15fr / 1fr / 1.2fr (spectrum, waterfall, signal). The waterfall shares the spectrum's plot margins and frequency mapping, so its columns sit directly under the spectrum's bins.

Each field has a header strip (min 38px, 6px 12px padding, soft rule below) holding title, unit, legend and segmented controls, right-aligned by a flexible spacer. Data fields fill edge to edge inside their rules; text cells carry their own 10 to 12px horizontal padding. The title block is a table plus a three-column definition grid of cells.

Below 1040px wide or 660px tall the sheet grows to content height and stacks to one column with fixed plot heights (320 / 240 / 340px). Below 560px the desk margin and side frame drop away and the cell grid becomes two columns.

### Setup page
The [setup page](tools/xyz-setup.template.html) is the same sheet for settings. It grows with its content. The rows are header, five state cells (value 17px) under the headings Node and Machine, a plain-language list of findings, the guide for the first start when it is open, the stations, the lower row and the bar for changes. Text uses the darker secondary tokens of the live view's left column.

- **Stations:** five fields side by side in the order of the signal, with a small chevron on each dividing line. Title 15px, a picture of fixed height (278px), a hairline, then the controls. Trigger is wider because it has eight settings.
- **Picture:** ink lines on sepia grid, drawn for the width in pixels so text stays 12px. It always shows the wanted value and glides there in about 300 ms, without motion under reduced motion. A picture without measured data says in its info card that it is a sketch.
- **Control:** name 12px with info button, value 15px 600 in an underlined field, slider with a 3px track. Up to four short options are a segmented control, longer ones a select. The line for a note is always reserved, so nothing moves when a plan begins.
- **Planned:** blue `#1459a8` on a 10 % wash of the focus blue, with the value now in the node and **Undo**. Blue means "not in the node yet" and nothing else. Amber stays for a change that the node already knows and that waits.
- **Writes to the node:** yellow `#f7cf46` with ink text and an ink border, as in GSVmulti. Only the button that changes the memory of the node has it, at one place (`--write`). Provisional until the owner decides. The result stands in the bar with a check or a warning icon, never by colour alone.
- **Guide:** steps with their number on the left (264px), the open step beside them. The number carries the order. A done step has a green disc with a check, the open one the desk tint. Commands stand in a mono field with one button below.
- **Bar:** sticks to the lower edge, counts the changes and opens the review above itself. On a narrow screen it sticks only while something is planned.
- **Lost connection:** values and lamps turn gray, tints disappear, the pictures fade to 55 %.

Below 1240px the stations take two rows, below 1000px two columns, below 680px one.

### Firmware tour
The tour's sheet has three rows: header, main and a timeline footer, each divided by 1.5px ink rules. Main has two columns: the drawing field, and a title block of 372 to 460px (350px below 1180px). The drawing field holds the bench on 20px minor and 100px major sepia paper. The bench fills the full width at the top; a band of at least 44% of the field (330px at most) stays free below it for the callout, so code never covers a part. The title block opens with the step heading, narration and data path diagram over a 1.5px ink rule, then stacked fields with 16px side padding. Below 980px everything stacks in reading order: text, drawing, code, fields. Back, Play, Step and the position sit in a bar fixed to the bottom edge, 44px tall.

Below 980px wide the page stacks. The narration moves above the drawing. The drawing zooms to a 47:40 window (470 × 400 drawing units) centred on the step's target and clamped to the bench, at most 60vh tall. The callout flows under the drawing with a 10px margin, and the leader is hidden. The same breakpoint, or a height under 640px, lets the sheet grow to content height. Below 620px the desk margin and side frame drop away and field padding narrows to 12px.

## Elevation & Depth

Flat by construction. Depth comes from rule weight and from the sheet sitting on the desk. Inside the 3D view the board casts a soft flattened shadow onto the graph-paper floor (ink at 13% alpha), which is part of the model, not the UI.

### Shadow Vocabulary
- **Sheet on desk**: `0 1px 2px rgba(21,25,30,0.06), 0 8px 24px rgba(21,25,30,0.07)`; the sheet only.
- **Tooltip**: `0 2px 8px rgba(21,25,30,0.12)`; hover readouts only.
- **Live lamp halo**: `0 0 0 3px rgba(31,122,58,0.16)`; the status lamp while streaming.
- **Annotations**: the tour's code callout and part spec card reuse the tooltip shadow. They are annotations pinned over the drawing, like the tooltip, not fields.

### Named Rules
**The Rule-Weight Rule.** Hierarchy is drawn, not lifted: 1.5px ink for the sheet frame and major field boundaries (header, left column, title block top), 1px ink between sibling fields and title-block sections, 1px soft rule within a field.

## Shapes

Square fields and sharp rules. The only rounding is a 3px corner on controls (buttons, segment ends, badge, tooltip), 2px on swatches, and full circles for the status lamp and record dot. Fields, plots and the title block have no radius. Icons are inline 16px SVG line drawings at 1.5px stroke, or simple filled SVG shapes (play, pause), in `currentColor`.

Scrollbar thumbs are the one larger rounding (6px), drawn in Scrollbar Thumb with a 3px border in the surface colour. They are browser chrome, not a shape for content.

### Bench drawing conventions
- **Boards** are white with a 1.5px ink outline (2.2px when in play). Detail lines are 1px ink. Board corners follow the real parts (3 to 4 drawing units for the ST boards and the PC, 14 for the XIAO, 8 for its USB-C shell). An optional part, such as the USB-UART adapter, has a dashed outline.
- **Connectors and packages** are filled with a 45° ink hatch (6-unit pitch, 0.8 stroke at 45% opacity) inside a 1px ink outline. Solid ink marks the sensor chip.
- **Pads** are white circles with a 1.2px ink stroke; mounting holes use a 1px Pencil Gray stroke.
- **Wires** are 2.4px round-capped strokes in their signal colour, 4.2px when in play. The ribbon is an 18px Soft Rule band with Pencil Gray edges.
- **Dimming.** When a step is in focus, only the shapes (rect, circle, path, line) of parts and wires not in play fade to 0.42 opacity over 260ms (expo-out). Hover dimming uses 150ms. Their text keeps full opacity, so every label stays readable.
- **Hover and selection.** Hovering or focusing a part or wire keeps it and everything it connects to at full strength; other shapes step back to 0.2 and their text to 0.45, over 150ms. A hovered wire gets 9px ink rings at both ends, and an ink tag (12px 600, white, 3px corner) names the signal and its pins, placed clear of boards and pads. Rows in the title block light the parts they describe the same way. A clicked part keeps a 3px outline while its spec card is open, and the bench stays keyed to it.
- **Spec card motion.** The card grows out of the clicked point (clip-path circle from 8px and scale from 0.94) over 320ms with a slow-start ease, so the circle stays readable; opacity settles in the first third, and one ring pulses on the part. It closes in 140ms ease-in. Reduced motion fades it in and hides it at once.
- **Feedback.** The play button swaps its play and pause icons with a 180ms scale-in (none under reduced motion). A value that a step changes flashes from a 32% Focus Blue wash to the Change Mark over 1100ms. The step progress bar fills with `scaleX`, never `width`.
- **Drawing in.** A wire that comes into play on a step change is drawn like ink from the end its data leaves, over 560ms with `cubic-bezier(0.16, 1, 0.3, 1)`. Reduced motion shows it at once.
- **Wire labels** are 11px 600 ink with a 3.5px sheet-colour halo (`paint-order: stroke`), so a label stays legible where wires cross it.
- **Text on the bench**: part names 13px 650, sublines 11.5px Ink Gray, pin numbers 10.5px Pencil Gray.

## Components

### Buttons
Ink-outlined, compact, drafting-tool plain.
- **Shape:** 3px corner, 32px tall, 12px side padding, 1px ink border, 7px gap to a 15px icon.
- **Default:** white with ink text. Hover: Hover Wash. Active: Desk Gray.
- **Primary:** ink fill, white text (Connect). Hover #2c333b, active black.
- **Quiet:** soft-rule border, ink-3 border on hover (Simulate, Hold, Set level, Reset view).
- **Compact:** 24px tall, 12px text, 9px padding, for field-header actions.
- **Record (armed):** red border and text on a faint red tint, filled red dot that blinks in 1.2s steps while live (stops under reduced motion).
- **Disabled:** 38% opacity, not-allowed cursor.
- **Focus:** 2px blue outline, 2px offset, on every focusable element.
- **Transitions:** background, color and border at 150ms ease-out; removed under reduced motion.

### Segmented controls
- 24px tall, 12px medium text in Ink Gray, soft-rule borders collapsed by -1px, 3px corners on the outer ends only.
- Pressed (`aria-pressed="true"`): ink fill, ink border, white text. A single toggle (Average) is a one-segment group.
- In the sheet header, beside 32px buttons, a segmented control is 32px tall with 10px padding (the tour's Slow / Normal / Fast pace).

### Status lamp and badge
- 9px circle: idle gray, green ok, green with halo when live, amber warn, red bad (status text also turns red).
- Simulated-data badge: amber 1px outline, amber 12px semibold text, 3px corner, shown whenever data is synthetic.

### Title block
The sheet's Schriftfeld, read at a glance from the bench. The live view's left column darkens the secondary tokens for it: Ink Gray #333b44, Pencil Gray #3f4852, Soft Rule #b9beb8.
- **Section heads** are Desk Gray bands with a 14px 650 title and an ink rule below.
- **Axis tables** put X, Y and Z in columns and the features in rows, values 15px 600, with an ink rule under the header and after the label column, soft rules elsewhere.
- **Definition groups** sort rows by topic under a 13px 650 heading: label 13px Ink Gray, value 14px 600 at a fixed 138px, no rule between rows, a soft rule between groups. The section head names the source once; only a row from another source repeats it. Rows without a value collapse into one line on the Hover wash.
- **Cell grid:** three columns, label 13px over value 14px 600, ink rules between sections, and a full-width device-report cell.
- **Attention mark:** normal values stay ink. A warning is #7d4600 on an #ffe3b5 wash with a triangle, a critical value #a81616 on #fddcdc with an octagon (an arrow for above or below in the axis tables), 3px corner. The icon carries the meaning without colour. The row or cell behind it gets a lighter wash (#fff6e6 or #fdf1f1) and the row's topic icon takes the colour. In the axis tables the mark is a button to the window in the plots.
- **Topic icons:** 16px, one 1.35px round stroke without fill, Pencil Gray beside a label and ink beside a heading. Decorative only: the label is always there. They stand beside section and group heads, the features in the axis tables and the node's settings and health rows, not beside every value.
- **Info button:** a 14px circled *i* after the label with a 24px hit area. Pencil Gray at rest, focus blue on hover, filled focus blue while its card is pinned.
- **Meter:** 64 by 9px, 1px Ink Gray outline, filled from the left with what is used; amber #d07400 or red in the warning states. A 2px ink notch marks where the warning starts.

### Info card
One card for the info buttons and for the windows of the plots: white, 1px ink border, 3px corner, the tooltip shadow, at most 330px wide, 13px text under a 650 title. A soft rule separates what to expect or the verdict. Hover shows it, a click pins it and reveals the x. It fades and rises 4px in 130 to 180ms and glides from cell to cell within one plot.

### Motion
Motion only connects two states: cards, hover washes, meters (400ms) and attention colours ease with CSS. The left column is updated in place so that its elements keep their transitions and focus. In the plots the linked-window mark and the value axis glide to their goal. Nothing moves on its own except the scrolling data and the status lamps. `prefers-reduced-motion` turns all of it into direct changes.

### Plot fields
Sepia graph paper with an ink L-axis (left and bottom), 11px Pencil Gray ticks, axis traces at 1.5px (spectrum) or 1.25px (signal lanes). The strongest peak gets an ink triangle marker and a haloed label. Hover shows a dashed ink crosshair (55% alpha, 3/3 dash) and a white tooltip with a 1px ink border. The linked window of the trend plots is a Change Mark blue column (13% wash, 1px edges) with a 2px ring around its value. Trend axes zoom to the values in view; a trigger outside the frame is an arrow with its value at that edge.

### Waterfall (signature)
Newest row on top, sepia density ramp, column-aligned under the spectrum's frequency axis so a peak can be traced straight down into its history.

### 3D orientation view
A model of the STEVAL-MKI208V1 board (blue PCB, black package, gold header pins, white silkscreen, as the physical part) over a sepia graph-paper floor with a soft shadow, plus an XYZ gizmo in the axis colors with haloed ink letters. Drag to orbit, double-click to reset. The board's materials depict the real part and are not palette tokens.

### Leader and callout (signature, firmware tour)
Code is called out the way an assembly drawing calls out a fastener.
- **Callout:** sheet white at 97%, 1px ink border, 3px corner, tooltip shadow. It sits in the band under the bench, 420 to 780px wide (74% of the field). On a step change its content rises in from 35% opacity and 5px below over 260ms, after the step title and narration (40ms stagger); reduced motion keeps the fade only.
- **Callout head:** one row. File name in 650 ink and line range in Ink Gray, or a tab per reference, and a compact quiet "Whole file" button at the right. The selected tab has a 2px ink underline and 650 text.
- **Leader:** a 1px ink polyline with one bend at most. It starts at the callout's top edge with a 2.5px dot, rises straight, and may bend once toward the target. The route is chosen so it does not cross boards, pins or labels. On a wire it lands at a point clear of boards and text. It ends in an 11px ink ring around a 2.5px dot. When the step changes, the leader grows from the callout toward the target over 220 to 520ms, depending on its length, with `cubic-bezier(0.16, 1, 0.3, 1)`. Its end ring fades in as it arrives, and one 1.5px ink ring then expands to 2.6× and fades over 760ms. Pointing at the callout repeats that ring. Reduced motion fades the leader in over 200ms and keeps the ring as a fade without scaling.
- **Listing:** the shared indent of the shown lines is removed. Lines carry a 58px line-number gutter (46px below 620px). Long lines wrap only at token boundaries (after an opening bracket, a comma, `::` or `->`), and a wrapped line hangs 4ch past its own indent, never under the line numbers. Highlighted lines get the Change Mark wash and an ink line number; context lines are Pencil Gray, at least one above and below, more around a short reference.
- **Length:** a callout highlights 12 lines at most; the generator refuses a longer range. When the lines still overflow the band, a "Show all lines" button grows the callout over the drawing.
- **Below 980px:** the callout flows under the drawing at full width, and the leader is hidden.

### Byte packets
Ink tags with sheet-white 11px 600 text, 18px tall, 3px corner. A packet rides 14 drawing units above its wire, along the ribbon and the jumper in the direction the data moves. It travels with an exponential ease-out over 650, 1050 or 1500ms (Fast, Normal, Slow pace). Several packets run in sequence; each fades out over the last 6% of its run, except the last. Under reduced motion each packet appears at its destination at once, stacked 20 units apart.

### Step timeline
The footer is the tour's chapter strip. A position cell at the left shows the step number (17px 600) and opens the contents, a dialog with every chapter and step in columns. Only the current chapter shows its ticks, one per step, so the strip keeps its width as chapters are added. Ticks are 12px tall inside a 26px target with a 1px Pencil Gray border. Past steps are filled Pencil Gray. The current step has a 1.5px ink border and fills with ink as Play advances. The current chapter gets a 3.5% ink wash and 650 text; passed chapters are Pencil Gray. Below 1180px the other chapters shrink to their number. Below 980px the strip gives way to the fixed bar.

### Data path diagram (firmware tour)
Nine boxes in two rows under the narration show the way from the sensor FIFO to USB or TCP. Outlined in Pencil Gray at rest, filled with ink when the step works there. A box is a link to the step that explains it.

### Definitions (firmware tour)
A technical term carries a dotted underline at its first use. Activating it shows one or two sentences on the Hover wash below the narration. No tooltip, so it works by touch and keyboard.

### Title block fields (firmware tour)
Each field folds to its heading. The fields a chapter needs are open, and a field opens when a step changes it. The same cell grid as the live view, in two columns: label over value, values 13px 600, changed values on the Change Mark wash. Task lanes show core, task name and a lamp state; running is green with the live halo, sending is amber. The FIFO gauge is a 12px ink-outlined bar filled with ink, with the watermark as a 1.5px Interrupt Slate mark that overhangs the bar by 4px. The ring is a 32-column grid of 9px cells: free Soft Rule, waiting Ink Gray, the newest outlined in ink.

## Do's and Don'ts

### Do:
- **Do** divide the sheet into fields with ink rules (1.5px frame and major boundaries, 1px between fields, soft 1px inside).
- **Do** draw every grid in sepia `rgba(150,124,84,a)` at 0.1 minor / 0.3 major, aligned to the data's own ticks.
- **Do** label every axis color with X, Y or Z.
- **Do** keep numbers tabular and in the system UI sans.
- **Do** keep stream health (rate, CRC errors, index gaps, device report) in the title block beside the analysis.
- **Do** mark simulated data with the amber badge whenever it is shown.
- **Do** print a signal's name beside every wire drawn in its signal colour.
- **Do** dim parts not in play by fading their shapes to 0.42 and leave their labels at full opacity.
- **Do** route a leader as a 1px ink line with one bend at most, clear of boards, pins and labels, ending in a ring and dot.
- **Do** place code callouts in the band below the bench so they never cover a part.

### Don't:
- **Don't** turn fields into floating cards with radius and shadow; the sheet is one surface.
- **Don't** add a dark or neon oscilloscope theme; the page is light-only.
- **Don't** use hue for decoration; color means an axis or a status.
- **Don't** load webfonts or CDN assets; the page stays a single offline file.
- **Don't** set labels, values or headings in Cascadia Mono; it is for source and log text only.
- **Don't** add syntax-highlighting hues to source listings; weight, italics and grays carry the tokens.
- **Don't** reuse a signal colour for decoration or for a different signal.
