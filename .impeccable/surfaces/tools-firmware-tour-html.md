---
version: 1
slug: "tools-firmware-tour-html"
primary_target: "tools/firmware-tour.html"
related_targets: ["tools/firmware-tour.template.html"]
---

# Firmware tour

Scope: `tools/firmware-tour.html`, generated from `tools/firmware-tour.template.html` by `scripts/generate_firmware_tour.py`. Visitor mode: Read.

Audience: firmware and hardware developers on the team who want to understand how the firmware in `main/` and `components/wifi/` runs on the bench (XIAO ESP32S3, MKIGIBV2, STEVAL-MKI208V1). Job: step through boot, sensor init, the block loop, data out, shell and logs, and stop, seeing at each step which wires carry what and which source lines do it. Content: real source embedded at generation time, narration per step, constants from code and datasheet only. Constraints: single offline file, no CDN or webfonts, English, light only, simulated walkthrough clearly labelled, Firefox/Chrome/Edge.

Memorable moment: a leader line runs from the lit wire on the drawing to a callout holding the exact source lines, and a byte label travels along MOSI then MISO.

Unresolved: live Web Serial coupling is a follow-up.

## Direction contract

THESIS: The bench drawing is the page. Code is an annotation pinned to the part it moves, the way an assembly drawing calls out a fastener. It refuses the IDE split of code pane beside a diagram thumbnail.

OWN-WORLD: The Drawing Sheet from DESIGN.md: white sheet on the grey-green desk, ink frame and field rules (1.5px major, 1px between fields), sepia drawing grid, Segoe UI with tabular numerals, Cascadia Mono only for source. Hue means signal identity (CS, SCK, MOSI, MISO, INT1, power, USB, UART), always printed beside its name, plus the amber simulated badge.

STORY: The reader learns which task, core, pin and register each line of firmware touches. They believe the tour because every line shown is the current source and every pin matches the wiring docs. They step, play, jump chapters and click parts.

FIRST VIEWPORT: Header with title, simulated badge and transport controls at right. Drawing field across about two thirds of the width: sensor bottom left, ribbon, adapter, jumpers, XIAO, USB to PC, antenna. One callout with file:line and 4–12 source lines on a leader to the active part. Right title block: step heading, narration, readout cells, FIFO gauge, ring, task lanes. Bottom border: the chapter timeline with a contents list. Primary action: Step / Play in the header.

FORM: Annotated drawing, position 3 of my ordered list, dealt lead. seed:2370762819e2ca38

SIGNATURE INTERACTION AND MOTION: The leader line re-routes to the newly active part while byte labels travel along the lit wire with exponential ease-out; reduced motion places them at their destination.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
