# Modular sensor PCB: V1.1 rework plan

[Carrier Rev A, the current design](../../hardware/v1/README.md) · [Verification](../../hardware/v1/verification/README.md) · [V1 plan](modular-sensor-pcb.md) · [Plan review](modular-sensor-pcb-review.md) · [Part selection](modular-sensor-pcb-v1.1-parts.md)

V1.1 was the plan of 2026-12-18 to rework the two-board design V1 into something that can be ordered. It lists the weaknesses of V1, the decisions taken and the work packages. Two parts are still in use: the findings, because Rev A answers them, and [section 7](#7-rail-enclosure-bopla-euromas-x-xt-090604-wl) on the BOPLA enclosure for rail vehicles.

> [!NOTE] Historical plan, V1.1 was not built
> [Carrier Rev A](../../hardware/v1/README.md) replaced this plan on 2026-12-22: one M8 connection for either an external IIS3DWB or a strain-gauge bridge instead of the internal DF40 stack and the load port. Use the [current fit report](../../hardware/v1/fit.md) for machining.

| Finding or decision | Outcome in Rev A |
| --- | --- |
| R1, R2, D4: speed inputs | Done: Schmitt triggers and 36 V TVS. The fitted divider suits [5 V and open-collector encoders](../../hardware/v1/verification/README.md#which-encoder-fits-the-speed-input) |
| R3, D5: bus to the load card | Not needed, the card port is gone |
| R4, R5: ground planes and speed tracks | In1 is one plane. In2 has [two areas and 61 track segments](../../hardware/v1/verification/README.md#routing-and-return-paths). No critical neighbour of the speed tracks found |
| R6, R8, D3: daughterboard and DF40 | Gone, the sensor moves outside |
| R7: XIAO pads at the module edge | The XIAO sits at another place, its [fit](../../hardware/v1/fit.md#usb-c-access) was checked anew |
| R9, D2: support on the right side | Open. [Only H1 and H2 hold the carrier](../../hardware/v1/fit.md#nominal-clearances) |
| R11, D6: silkscreen and production data | Silkscreen done. Production files are released only after the review |
| R12, D7: temperature at the bearing housing | Open, still to be measured |

**Status on 2026-12-21, the last day of this plan:** D2, D3, D4 and D6 answered, D1 assumed as recommended, D5 and D7 open.

**Goal:** Turn the V1 draft into a board that can be ordered as a small prototype batch: correct speed inputs, intact ground planes, a defined mechanical stack, fabrication data and a readable silkscreen.

**Not in V1.1:** battery, boost converter for 10–30 V speed sensors, IEPE accelerometers, and a carrier with its own ESP32-S3 module instead of the XIAO (candidate for V2, [review F3](modular-sensor-pcb-review.md#f3-pin-budget)).

> [!NOTE]
> **In short**
>
> - **Answered:** D2 (the lid presses the carrier onto the right bosses), D3 (Hirose DF40 at 1.5 mm stack height, converted on both boards) and D6 (black mask, white silkscreen, ENIG, ME logo). D1 is assumed as recommended.
> - **D4 answered (2026-12-21):** Schmitt-trigger speed inputs with the 74LVC1G17 as proposed in the [part selection](modular-sensor-pcb-v1.1-parts.md#1-speed-input-per-channel-d4); the transistor stage (MMBT3904, or the NSBC114ED that was also considered) is dropped because it has no hysteresis and a drifting threshold. The TCA6408A (8 ports, VQFN-16) replaces the TCA9536 I/O expander, so its spare ports can serve the optional strain-gauge ADC.
> - **Open:** D5 (J2 bus protection) and D7 (temperature at the bearing housing). Parts for D5 are proposed.
> - **Done or prepared:** package 1 (generator in the repository), R10, and the V1.1 layout rules behind `PCB_V11_LAYOUT=1`.
> - **Next:** the layout (package 4) and the fit with the populated stack (package 5), then fabrication data, review and a prototype batch.

| Section | Content |
| --- | --- |
| [1. Starting point](#1-starting-point) | Review findings R1–R12 and their status |
| [2. Decisions](#2-decisions-before-the-rework) | D1–D7 with recommendation and answer |
| [3. Work packages](#3-work-packages) and [4. Order](#4-order) | Eight packages, each with its check, and how they depend on each other |
| [5. Progress](#5-progress) | What is done, with the decision material |
| [6. Product goals](#6-product-goals-2026-12-18) and [7. Rail enclosure](#7-rail-enclosure-bopla-euromas-x-xt-090604-wl) | Look, competitors and the BOPLA enclosure |

![Blender render of the V1 assembly: carrier with XIAO footprint and USB-C socket, vibration daughterboard on the left](../../hardware/v1/renders/photo-assembly-front.jpg)

## 1. Starting point

Facts settled on 2026-12-18:

- The node mounts to the stationary bearing housing of a machine shaft. V1 is powered from the XIAO's USB-C only.
- The enclosure is plastic. Copper near the bosses cannot short to the case.
- The GSV enclosure has four bosses. The Rev01 board had Ø2.6 mm holes at all four, at (9.75, 4.75), (9.75, 24.75), (44.75, 4.75) and (44.75, 24.75) mm. V1 uses only the left two, because a screw head at the right bosses would overlap the XIAO by about 1.2 mm. [Enclosure fit](../../hardware/v1/fit.md)

The schematic, netlist and the pinouts of the IIS3DWB, TPS22919, TCA9536, PESD24VS1UA and XIAO are verified. ERC and DRC report no violations. The review of the V1 draft found:

| # | Finding | Evidence | Status |
| --- | --- | --- | --- |
| R1 | The speed input stages switch at about 1.8 V, drifting from 1.5 V (hot) to 2.3 V (cold), with no hysteresis. With a 3.3 V pull-up, the open-collector option does not switch reliably in the cold | Divider 20 kΩ / 10 kΩ into the MMBT3904 base, R17–R19 and R26–R28 | Parts proposed (package 2) |
| R2 | D5/D6 conduct in normal operation with signals above about 24 V | [Checklist item](modular-sensor-pcb.md#review-checklist) | Parts proposed (package 2) |
| R3 | An unpowered front end on J2 can hold SDA/SCL low. U2 then cannot switch `VMEAS` on | U2 and J2 share SDA/SCL | Parts proposed (package 3) |
| R4 | The router uses In2 for signals. The In2 ground zone falls into three pieces, and the SPI lines on B.Cu (SCK 30 mm, MOSI 37 mm, MISO 27 mm) run over it | `hardware/v1/carrier/carrier.kicad_pcb` before the DF40 change | Open, rules prepared (package 4). Current figures in [progress](#5-progress) |
| R5 | High-impedance speed nodes run next to digital lines: INT1 beside MID_A for 13 mm at 0.24 mm, CS1 beside MID_B for 5 mm, MISO beside SCK for 11 mm | Coupling check of 2026-12-18, before the DF40 change | Open, rules prepared (package 4) |
| R6 | GND tracks cross under the IIS3DWB body | Vibration board F.Cu | Open, rules prepared (package 4) |
| R7 | XIAO pads 1 (D0) and 14 (5 V) end inside the module edge, so they cannot be side-soldered. The XIAO corner overhangs the outline at the USB tab (courtyard 1.4 mm with the F2 outline) | `V1.pretty/XIAO.kicad_mod` | Open (package 4). With F2, the pad extension needs a 5.1 mm inside radius at the right cutouts ([outline study](../../hardware/v1/verification/outline-study/outline-study.md#f-every-corner-at-most-90)) |
| R8 | The 1.27 mm header and socket at J1 are taller than the 3 mm spacer gap | 3D model of 2026-12-18 | Resolved by D3 (DF40 at 1.5 mm) |
| R9 | The carrier rests on the right bosses without fixing. XIAO and Wio-SX1262 can move with the vibration | [Enclosure fit](../../hardware/v1/fit.md) | Partly, see [progress](#5-progress) |
| R10 | The R33 bridge has no paste, so the default-closed jumper is a manual soldering step | `V1.pretty/Bridge.kicad_mod` | Done: R33 is a 0 Ω 0603 resistor |
| R11 | Fabrication data are missing: no stackup, no reference designators or polarity marks on the silkscreen, no Gerber, drill or placement files | Both boards | Open (package 6); stackup defined (D6) |
| R12 | The ESP32-S3R8 is rated to 65 °C ambient. The bearing housing temperature is unknown | [Checklist item](modular-sensor-pcb.md#review-checklist) | Open (D7) |

## 2. Decisions before the rework

| # | Question | Recommendation | Status |
| --- | --- | --- | --- |
| D1 | Which source is the master for V1.1? | Keep the existing generator: move `gen.py`, `pcb.py`, `route.cpp`, `check.py` and `view.py` from the temporary folder of the V1 draft to `hardware/v1/tools/`, so that both boards can be regenerated and checked. The KiCad files become the master once the layout is frozen for company review | Open. Package 1 is done assuming this recommendation |
| D2 | How is the right side of the carrier held? | Press the carrier onto the right bosses from the lid with two spacers or a foam pad, and check it in the FreeCAD fit. Bonding is the fallback. Screws are only possible after the XIAO moves, which is a V2 topic | **Answered:** the lid presses the carrier onto the right bosses as a start. Bonding or potting the enclosure can follow later |
| D3 | Which board-to-board connector at J1, and which stack height? | Select the connector pair first, then set the spacer height to its mated height. Check a low-profile SMD pair such as Hirose DF40 against a 1.27 mm header and socket with a taller spacer. The lid clearance and the sensor coupling decide. Use metal spacers so that the screw stack couples the sensor rigidly | **Done:** Hirose DF40, 12 contacts, 1.5 mm stack height. Converted on both boards, see [progress](#5-progress) |
| D4 | Which speed input topology? | A Schmitt-trigger buffer (single gate, 5.5 V tolerant input, 3.3 V supply) after a series resistor and a divider set by population: about 1:1 for 5 V signals and about 1:5 for 24 V signals, which puts the threshold near 8 V. TVS with at least 33 V standoff. Open-collector pull-up from 5 V only. Alternatives: a comparator with hysteresis and an adjustable threshold, or an optocoupler if the cable needs galvanic isolation | **Answered (2026-12-21):** Schmitt trigger 74LVC1G17 as proposed in the [part selection](modular-sensor-pcb-v1.1-parts.md) |
| D5 | How is the J2 bus protected? | An I²C buffer with enable between the MCU bus and J2, enabled by `VMEAS`. It disconnects an unpowered card and needs no extra pin. Fallback: require every J2 bus device to run from `VLOG` (J2 pin 1) and document that rule | Open. Parts proposed; the review moves EN to U2 P2 ([part selection, section 4](modular-sensor-pcb-v1.1-parts.md#4-review-corrections)) |
| D6 | Silkscreen content | Board name, version and date, the ME-Meßsysteme logo and reference designators. The official logo file is provided separately, preferably as SVG | **Answered:** black solder mask, white silkscreen, ENIG, ME logo in bare gold-plated copper. Implemented, see [progress](#5-progress) |
| D7 | What if the enclosure exceeds 65 °C? | Measure first. Until then V1.1 keeps the XIAO. If needed, enable PSRAM ECC in firmware and size the capture buffer for the smaller usable PSRAM | Open: needs the temperature measurement (R12) |

## 3. Work packages

Each package ends with its check. Run `hardware/v1/3d/assign_models.py`, ERC, DRC with schematic parity and the netlist check after every regeneration; `hardware/v1/tools/build.ps1` runs them all.

1. **Tooling (D1).** Move the generator into `hardware/v1/tools/` and replace the temporary paths with repository paths. Document the commands in the [V1 README](../../hardware/v1/README.md#regenerate). *Check:* regenerating V1 from the repository reproduces the current netlists and a DRC with 0 violations.
2. **Speed inputs (R1, R2, D4).** Redraw both channels as decided. Select parts with PartsPlan and cite the datasheet pages for thresholds, hysteresis, input tolerance and TVS ratings. Keep test points on the input and output of each channel. *Check:* a calculation table for 5 V push-pull, 24 V push-pull and open collector at 5 V over −40 to 85 °C, plus the netlist check.
3. **J2 bus (R3, D5).** Add the buffer or document the supply rule in the README and on the silkscreen. *Check:* with `VMEAS` off and J2 unpowered, U2 must still be reachable (bench test on the prototype).
4. **Layout (R4–R7).**
   - Make In1 and In2 solid GND planes. Restrict the router to F.Cu and B.Cu and add ground vias next to signal vias.
   - Keep speed input nodes at least 0.5 mm away from digital lines, or separate them with a ground track.
   - Keep the area under the IIS3DWB free of tracks and route its GND pads outward to vias.
   - Add copper keepouts of about Ø5.5 mm on all layers at the four bosses.
   - Extend XIAO pads 1 and 14 to the module edge and resolve the outline overhang together with the USB-C access ([fit.md](../../hardware/v1/fit.md#usb-c-access): the XIAO now sits 2.3 mm back from the corner columns and the tab is 1.9 mm shorter). The carrier has the F2 outline (owner, 2026-12-21). Its R4 inside corners leave only 0.08 mm from extended pads to the edge; widen them to a 5.1 mm inside radius (0.51 mm), so the arc runs straight into the 90° tab tip ([outline study, section F](../../hardware/v1/verification/outline-study/outline-study.md#f-every-corner-at-most-90)).
   - *Check:* DRC with 0 violations, In1 and In2 each one filled polygon, and the coupling check with no sensitive pair under 0.5 mm over more than 2 mm.
5. **Mechanics (R9, D2).** J1 is placed (D3). Add the spacers and the lid support for the right bosses. Repeat the FreeCAD fit with the populated STEP files, including the Wio-SX1262, antenna cable, connectors and the 1.5 mm stack. *Check:* the fit report in [fit.md](../../hardware/v1/fit.md) shows no collision and states the support at the right bosses.
6. **Silkscreen and fabrication data (R11, D6).** Add reference designators, polarity marks, the board name, version, date and logo. Define the 4-layer 1.6 mm stackup. Export Gerber, drill, placement and BOM files. Run the Altium import test from the [V1 plan](modular-sensor-pcb.md#v1-draft-decisions-after-the-review). *Check:* the Gerber viewer shows all layers and the import opens the schematic and PCB together.
7. **Independent review.** Review the reworked boards with a separate reviewer and `partsplan:circuit-review`. Record the outcome in the [review checklist](modular-sensor-pcb.md#review-checklist).
8. **Prototype.** After company review, order a small batch, for example three to five boards. Bring them up following step 5 of the V1 plan, and measure the temperature at the bearing housing (R12).

## 4. Order

```mermaid
flowchart LR
    D1[D1 generator as master] --> P1[1 Tooling]
    D4[D4 speed input] --> P2[2 Speed inputs]
    D5[D5 J2 bus] --> P3[3 J2 bus]
    P2 --> P4[4 Layout]
    P3 --> P4
    D23[D2 and D3 answered] --> P5[5 Mechanics]
    P4 --> P6[6 Silkscreen and fabrication data]
    P5 --> P6
    P6 --> P7[7 Independent review] --> P8[8 Prototype]
    R12[Temperature measurement R12] -.-> P8
    classDef done fill:#d1fae5,stroke:#047857
    classDef open fill:#fff7ed,stroke:#c2410c
    class P1,D23,D4 done
    class D5 open
```

*Green: done or answered. Orange: open decisions. The dashed arrow marks the temperature measurement, which does not depend on the board.*

D1 enables package 1. Packages 2 and 3 can run in parallel once D4 and D5 are answered. Package 4 follows them, because the new parts change the placement. Package 5 needs D2 and D3, which are answered, and can run in parallel with package 2. Packages 6 to 8 run in sequence after packages 4 and 5. The temperature measurement (R12) does not depend on the board and can start as soon as the target machine is accessible.

## 5. Progress

State of 2026-12-18, evening, with later additions that carry their own date. The V1 CAD draft is commit `bb59130`, the USB-C access rework and the negotiated router are commit `68e6cdc`. ERC and DRC with schematic parity report 0 violations on both boards after all changes below.

### Decisions

- **Carrier outline F2** (owner, 2026-12-21). Every corner of the carrier outline is exactly 90°: R5.5 quarter-arc cutouts about the left case columns with straight legs, R4 inside corners and a 16.7 mm USB tab with sharp tips on the right. Implemented in the generator and rerouted: ERC and DRC 0, coupling unchanged, 0.50 mm from the tab tips to the columns in the case model (about 0.40 mm physical). [Outline study](../../hardware/v1/verification/outline-study/outline-study.md#f-every-corner-at-most-90) · [Fit](../../hardware/v1/fit.md#outline-f2). R7 then needs a 5.1 mm inside radius, see package 4.

- **D2.** The lid presses the carrier onto the right bosses as a start. Bonding or potting the enclosure can follow later.
- **D3, Hirose DF40 at 1.5 mm stack height, 12 contacts** (decided on 2026-12-18).
  - It leaves about 4.2 mm between the IIS3DWB and the lid.
  - Constraints from the [DF40 datasheet, page 5](https://partsplanai.com/d/431bf5260053f4fc60a099ed5d9f2bb60816155eb9184b8625264c6a887ddf0d?page=5): 0.3 A and 30 V per contact, operating temperature −35 to +85 °C, 30 mating cycles, vibration rating only 10–55 Hz at 0.75 mm. The screws and spacers must carry the daughterboard; the connector only carries signals. Only flat parts (0603 and smaller) may sit under the daughterboard, and its underside carries nothing but the connector.
  - The four extra contacts carry `SDA`, `SCL` (temperature sensor for D7, ID EEPROM) and `INT2`, `CS2`.
  - **Converted on both boards:** receptacle DF40B-12DS-0.4V on the carrier, plug DF40C-12DP-0.4V on the daughterboard underside, stack gap 1.5 mm. The pads match the KiCad 10 footprints `Hirose_DF40B-12DS-0.4V_2x06-1MP_P0.4mm` and `Hirose_DF40C-12DP-0.4V_2x06-1MP_P0.4mm`. `INT2` and `CS2` reach the XIAO through the open bridges R34 and R35 onto shared nets. Contact table, bridges and the Hirose model terms: [V1 README](../../hardware/v1/README.md#mcu-pin-map).
  - Still open: −35 °C against the rail profile, and the mated-height tolerance against the spacer.
- **D6.** Black solder mask, white silkscreen, ENIG finish, ME logo as bare gold-plated copper. The generator writes this stackup into both boards. The logo sits on the daughterboard with `VIB` and the revision, and on the carrier top right of the `FE` label. The carrier underside carries `SENSOR NODE` with the revision and `ME-Meßsysteme 2026` in silkscreen. The V1.1 placement may move the carrier logo to a larger free area. The logo is rebuilt from rectangles of the official image (teal #00B5AF).

### Packages

- **Package 1 done, assuming D1 as recommended.** The generator is in [hardware/v1/tools/](../../hardware/v1/tools/) with repository paths. `build.ps1` regenerates both boards, assigns the 3D models, runs ERC, DRC with schematic parity, the netlist check and the plane and coupling check, and exports PDF and STEP. A routing failure now stops the build before the board file is rewritten. Before the changes below, the regenerated boards matched the V1 files: identical schematics, BOMs and footprint libraries, and the same 503 tracks and 79 vias.
- **Packages 2 and 3, part selection proposed.** [Part selection](modular-sensor-pcb-v1.1-parts.md): 74LVC1G17 Schmitt buffer with TSD36 TVS, divider by population and a 5.1 V Zener clamp for the speed inputs; TCA9517 for J2. The review added SPI isolation on J2, series resistors on the shared `IRQ` net and a separate enable for the TCA9517. The output polarity changes from inverting to non-inverting.
- **Package 4 prepared, not done.** The V1.1 layout rules are in the generator behind `PCB_V11_LAYOUT=1` ([V1 README](../../hardware/v1/README.md#regenerate)). With them, the old grid router failed to connect four to nine nets on the V1 carrier placement and the GND pads under the IIS3DWB. The negotiated router (2026-12-18) connects every net under these rules in a router-only test, but 14 of 64 carrier signal vias got no GND via next to them. A full test build on 2026-12-21, recorded in commit `5377438` on a branch that was not merged, passed DRC and the strict coupling check with 56 of 59 vias stitched. If the router still falls short with the new parts from packages 2 and 3, route by hand in KiCad or Altium.
- **Coupling check on the current boards (after the DF40 change, the XIAO shift for USB-C access and the negotiated router).** Carrier In2 is two GND pieces and carries 38 track segments (33 before the DF40 change). Speed nodes under 0.5 mm from other nets: MID_B beside SDA for 3.7 mm on In2 and MID_B beside V5 for 2.4 mm on B.Cu. The daughterboard's In2 carries 2 track segments. Package 4 tidies the layout.
- **Freerouting 2.6.0 tested** (installed under `C:\Users\PaulBrand\Tools\freerouting-2.6.0`). With In2 declared a plane layer it routes the unchanged V1 carrier on F.Cu and B.Cu in 36 s with 48 vias and no unrouted nets, and both inner layers stay single GND planes. With a `Speed` net class at 0.5 mm clearance three connections stay open on the V1 placement; the coupling check then shows no speed node closer than 0.5 mm to another net. The generator does not call Freerouting yet.
- **R9, partly.** B.Cu tracks and vias keep 2.75 mm away from the right bosses. F.Cu was left for D2, because XIAO pads sit inside that circle. D2 is answered now; settle the F.Cu keepout in package 4.
- **R10 done.** R33 is a fitted 0 Ω 0603 resistor. R14 and R15 stay open solder bridges.

- **Soldered SD NAND, decided** (2026-12-21; PCB now, firmware later). 1–8 GB in LGA-8 on the sensor SPI bus with its own chip select and a load switch, for raw recordings on suspicion, one reference recording per day and a buffer during link outages. Run it as a ring buffer that deletes the oldest recordings when full. Find a free pin for the chip select.

### Decision material

- **D3:** renders of four J1 options (1.27 mm header and socket, Hirose DF40 at 3.0 and 1.5 mm stack height, soldered header) in the enclosure; the lid sits 8.2 mm above the carrier top. [J1 options](../../hardware/v1/renders/j1-options.png)
- **D6:** [colour variants](../../hardware/v1/renders/colour-variants.png).
- Current KiCad and Blender renders: [V1 README](../../hardware/v1/README.md#renders).

## 6. Product goals (2026-12-18)

- **Professional, high-quality look.** The boards should look tidy and deliberate: clear functional blocks, ordered connections, aligned parts and labels, consistent silkscreen. Check in package 4 how far this goes together with a small, efficient layout and the required functions and compatibility, and record the trade-offs. The KiCad renders (`render.py`) and the Blender renders (`render_blender.py`) show each layout round without opening KiCad or Altium.
- **Competitor analysis.** Survey competing vibration sensor nodes and measuring amplifiers (wireless and wired condition monitoring nodes, compact strain gauge and IEPE amplifiers) and work out how this node can be the better product. The current unique selling point is that it would be the smallest measuring amplifier on the market; verify that claim with dimensions and add further differentiators (price, sampling rate and bandwidth, on-node diagnosis, interfaces, modularity, battery life, robustness). Report: [competitor analysis](../research/competitor-analysis-sensor-node.md).
- **Rail enclosure.** The node must later also fit the BOPLA enclosure used for the rail measurements, see [section 7](#7-rail-enclosure-bopla-euromas-x-xt-090604-wl).

## 7. Rail enclosure: BOPLA Euromas X XT 090604 WL

The larger boxes used for the rail measurements are the BOPLA Euromas X XT 090604 WL in RAL 7035 (noted on 2026-12-18). The node must later be fitted to this enclosure as well: board mounting on its domes or a mounting plate, the battery connection and battery holder, cable entries and sealing. This is a separate work package after the GSV-32L4 enclosure fit.

**Sources:** [product page](https://www.bopla.de/en/enclosure-technology/euromas-x/abs-single-colour-with-wall-brackets/enclosure-abs-with-wall-brackets/xt-090604-wl-7035) (web research 2026-12-18), [article drawing 2K 5475.003.01](../referenz/pdf/BOPLA_EuromasX_XT090604WL_Zeichnung.pdf) (catalogue drawing, 2022-03-11) and the [series base drawing](../referenz/pdf/BOPLA_EuromasX_WL_Basiszeichnung.pdf) for the a/b/c legend. **The STEP model will be provided later**; BOPLA offers it only after a free registration with a confidentiality declaration ([3D data login](https://www.bopla.de/en/technical-data/3d-data-login)).

| Item | Value |
| --- | --- |
| Article | Order no. 07809064, ABS (STAREX HF-0660I, probably UL94 HB), light grey similar to RAL 7035, moulded wall brackets |
| Lid | 4 captive lid screws at 76.5 × 46.5 mm, foamed PU gasket |
| Protection | IP66/IP68 and IK07 on the product page; the series page says IP65 for ABS: confirm. EN 45545 is not stated for this article |
| Temperature | −25 to +70 °C |
| Outer size | 90 × 60 × 39.9 mm: base 24.9 mm and lid 15 mm high |
| Inner opening of the base | About 80.1 × 52.9 mm; it narrows towards the floor (draft) |
| PCB domes | Four, with Ø3.2 mm holes 6 mm deep for self-tapping screws, at about 54 × 43 mm spacing (read from the bottom view). Confirm the assignment of these two dimensions on the STEP model |
| Wall mounting | Holes Ø5 mm at 106.3 mm, keyholes 22 mm long; 121.3 mm over the brackets |
| Catalogue table | a1/a2/a3/a4 = 68.9/82.9/63.6/121.3, b1/b2/b3 = 38.9/52.9/33.6 and c1/c2 = 15/32.8 mm, without a legend. Probably dome spacing, interior, mounting plate and length over the brackets; check against the drawings |
| Accessories | Pressure compensation element DAE M12 (52041000) or DAE M6 7035 (52041060) |

**Open: board mounting.** The 29.5 mm wide carrier cannot reach domes 43 mm apart. Options:

- a mounting plate or adapter on the domes, for example BOPLA panel 07909060 ([drawing](https://www.bopla.de/fileadmin/product_data/Alle_Euromas_X/07909060_XM-XT-0906..WL-M.pdf)), or
- a wider carrier variant for this box that also takes the battery connector.

About 80 × 50 mm of floor leaves room for a battery beside the node; check the height against the lid.

## Related pages

- [V1 CAD draft](../../hardware/v1/README.md): the boards, pin map, renders and how to regenerate them
- [V1 PCB verification](../../hardware/v1/verification/README.md): the checks on the V1 design and which findings this rework fixes
- [Part selection](modular-sensor-pcb-v1.1-parts.md): parts proposed for D4 and D5
- [Implementation plan and review checklist](modular-sensor-pcb.md#review-checklist) · [Plan review](modular-sensor-pcb-review.md)
- [Enclosure fit](../../hardware/v1/fit.md) · [Competitor analysis](../research/competitor-analysis-sensor-node.md)
