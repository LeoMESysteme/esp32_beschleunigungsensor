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
rounded:
  none: "0px"
  sm: "3px"
  lamp: "50%"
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

## Colors

A near-neutral paper-and-ink palette with three categorical axis hues and three status hues; sepia is the only tint of the paper itself.

### Primary
- **Drafting Ink** (`ink`): the frame, every field rule, primary button fill, pressed segment fill, plot axes, peak markers and the strongest text. It is the system's one structural color.

### Secondary
- **Axis Orange** (`axis-x`): X traces, X swatches, X arrow of the 3D gizmo.
- **Axis Aqua** (`axis-y`): Y traces, Y swatches, Y gizmo arrow. Sits below 3:1 against white, so it never carries meaning alone.
- **Axis Blue** (`axis-z`): Z traces, Z swatches, Z gizmo arrow. Shares its value with `focus`.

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

### Named Rules
**The Paired Axis Rule.** An axis color never appears without its letter. Every trace, swatch, legend entry, lane and gizmo arrow carries X, Y or Z beside it, because aqua fails 3:1 on white.

**The Sepia Paper Rule.** Grids, zero lines and density shading are sepia; ink is for the frame, axes and markers. A grid line drawn in ink or gray reads as structure and breaks the paper.

**The Meaning-Only Color Rule.** Hue appears only for axis identity or status. Everything else is ink, gray or sepia.

## Typography

**Body Font:** Segoe UI Variable Text (with Segoe UI, system-ui, -apple-system, Helvetica Neue, Arial, sans-serif)
**Label/Mono Font:** none in use; numbers use the body face with tabular figures.

**Character:** The operating system's own UI sans, set compact and tabular, the way values are lettered into a title block. No webfonts: the page is a single offline file.

### Hierarchy
- **Title** (650, 17px, 1.2, -0.01em): the sheet identity in the header, once.
- **Readout** (600, 17px, -0.01em): roll, pitch and static |a| under the 3D view.
- **Panel title** (650, 13px): field headings (Orientation, Spectrum, Waterfall, Signal), followed by a unit line in Pencil Gray.
- **Body** (400, 14px, 1.4): base text.
- **Value** (600, 13px; buttons 500, 13px): title-block values and button labels. Axis-letter cells are 650.
- **Label** (400, 12px): `dt` labels, column headers (500), units, legend, segments (500), tooltip.
- **Plot tick** (400, 11px) and **plot annotation** (600, 12px): canvas text; annotations get a 3 to 4px white halo stroke so they stay legible over traces.

### Named Rules
**The Tabular Rule.** `font-variant-numeric: tabular-nums` is set on the body and inherited everywhere, so live numbers never jitter.

## Layout

A full-viewport sheet (`100vh - 24px`, minimum 640px) inset 12px from the desk. The sheet is a two-row grid: header, then main. Main is two columns: a left column of 340 to 392px (orientation field over the title block) and a flexible right column of three stacked plot fields at 1.15fr / 1fr / 1.2fr (spectrum, waterfall, signal). The waterfall shares the spectrum's plot margins and frequency mapping, so its columns sit directly under the spectrum's bins.

Each field has a header strip (min 38px, 6px 12px padding, soft rule below) holding title, unit, legend and segmented controls, right-aligned by a flexible spacer. Data fields fill edge to edge inside their rules; text cells carry their own 10 to 12px horizontal padding. The title block is a table plus a three-column definition grid of cells.

Below 1040px wide or 660px tall the sheet grows to content height and stacks to one column with fixed plot heights (320 / 240 / 340px). Below 560px the desk margin and side frame drop away and the cell grid becomes two columns.

## Elevation & Depth

Flat by construction. Depth comes from rule weight and from the sheet sitting on the desk. Inside the 3D view the board casts a soft flattened shadow onto the graph-paper floor (ink at 13% alpha), which is part of the model, not the UI.

### Shadow Vocabulary
- **Sheet on desk**: `0 1px 2px rgba(21,25,30,0.06), 0 8px 24px rgba(21,25,30,0.07)`; the sheet only.
- **Tooltip**: `0 2px 8px rgba(21,25,30,0.12)`; hover readouts only.
- **Live lamp halo**: `0 0 0 3px rgba(31,122,58,0.16)`; the status lamp while streaming.

### Named Rules
**The Rule-Weight Rule.** Hierarchy is drawn, not lifted: 1.5px ink for the sheet frame and major field boundaries (header, left column, title block top), 1px ink between sibling fields and title-block sections, 1px soft rule within a field.

## Shapes

Square fields and sharp rules. The only rounding is a 3px corner on controls (buttons, segment ends, badge, tooltip), 2px on swatches, and full circles for the status lamp and record dot. Fields, plots and the title block have no radius. Icons are inline 16px SVG line drawings at 1.5px stroke, or simple filled SVG shapes (play, pause), in `currentColor`.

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

### Status lamp and badge
- 9px circle: idle gray, green ok, green with halo when live, amber warn, red bad (status text also turns red).
- Simulated-data badge: amber 1px outline, amber 12px semibold text, 3px corner, shown whenever data is synthetic.

### Title block
The sheet's Schriftfeld: an axis table (Mean, RMS ac, Peak ac, Crest, Top peak) with an ink rule under the header and after the axis column, soft rules elsewhere; then a three-column cell grid (label over value) with ink rules between sections, and a full-width device-report cell. OK and failing values turn green or red.

### Plot fields
Sepia graph paper with an ink L-axis (left and bottom), 11px Pencil Gray ticks, axis traces at 1.5px (spectrum) or 1.25px (signal lanes). The strongest peak gets an ink triangle marker and a haloed label. Hover shows a dashed ink crosshair (55% alpha, 3/3 dash) and a white tooltip with a 1px ink border.

### Waterfall (signature)
Newest row on top, sepia density ramp, column-aligned under the spectrum's frequency axis so a peak can be traced straight down into its history.

### 3D orientation view
A model of the STEVAL-MKI208V1 board (blue PCB, black package, gold header pins, white silkscreen, as the physical part) over a sepia graph-paper floor with a soft shadow, plus an XYZ gizmo in the axis colors with haloed ink letters. Drag to orbit, double-click to reset. The board's materials depict the real part and are not palette tokens.

## Do's and Don'ts

### Do:
- **Do** divide the sheet into fields with ink rules (1.5px frame and major boundaries, 1px between fields, soft 1px inside).
- **Do** draw every grid in sepia `rgba(150,124,84,a)` at 0.1 minor / 0.3 major, aligned to the data's own ticks.
- **Do** label every axis color with X, Y or Z.
- **Do** keep numbers tabular and in the system UI sans.
- **Do** keep stream health (rate, CRC errors, index gaps, device report) in the title block beside the analysis.
- **Do** mark simulated data with the amber badge whenever it is shown.

### Don't:
- **Don't** turn fields into floating cards with radius and shadow; the sheet is one surface.
- **Don't** add a dark or neon oscilloscope theme; the page is light-only.
- **Don't** use hue for decoration; color means an axis or a status.
- **Don't** load webfonts or CDN assets; the page stays a single offline file.
