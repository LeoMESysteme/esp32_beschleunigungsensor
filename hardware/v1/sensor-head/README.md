# External sensor head Rev A

[Carrier](../README.md) · [Schematic PDF](board/sensor-head.pdf) · [BOM](board/bom.csv) · [Head drawing](mechanics/drawing.svg) · [Verification](#verification) · [Open points](#open-points)

A round 14 mm board with the ST **IIS3DWB** vibration sensor, glued into a hexagonal aluminium head. The head screws onto the magnet base **PCB Piezotronics 080A27**. A ready-made Binder M8 cable of at most 30 cm connects it to the [carrier port P4](../README.md#shared-sensor-port-p4) over 4-wire SPI. **Engineering draft: nothing has been ordered, built or measured. Measure the stud of the magnet base before machining the head.**

![Cutaway of the sensor head on the magnet base. The board with the sensor sits on the pocket floor above the threaded stud, six cores run from the cable to the solder pads](renders/section.jpg)

| Property | Value |
| --- | --- |
| Board | Ø 14 mm, 1.0 mm FR4, 2 layers, parts on top only, bottom is one ground plane with two pin holes |
| Head | Hexagon 22 mm, 13.5 mm high, pocket Ø 16 mm, 12 g complete, 20.4 mm high with the magnet base |
| Cable | Binder 77 3505 0000 50706-0200, Ø 5.6 mm, cut to 0.30 m |
| SPI clock | **4 MHz recommended** until measured. 5 MHz works by calculation with little reserve, 10 MHz is too fast for reading, see [signal integrity](#signal-integrity) |
| Axes | Z out of the board, away from the machine. X and Y lie in the mounting plane, Y points away from the cable |

## Pin table

> [!WARNING]
> **Solder by contact number, never by colour.** The cable with the plug and the socket leads in the carrier use different colours for contacts 1 to 4. Brown is contact 2 in this cable and contact 1 at the carrier, white the other way round. Swapped by colour, MOSI and CS change places.

| Contact | Signal | Colour in this cable | Carrier socket lead | Carrier net | Sensor pin |
| --- | --- | --- | --- | --- | --- |
| 1 | MOSI | White | Brown | SENSOR_1 | 14 SDI |
| 2 | CS | Brown | White | SENSOR_2 | 12 CS |
| 3 | SCK | Green | Blue | SENSOR_3 | 13 SPC |
| 4 | GND | Yellow | Black | GND | 6, 7 |
| 5 | MISO | Grey | Grey | SENSOR_5 | 1 SDO |
| 6 | 3.3 V | Pink | Pink | SENSOR_6 | 5, 8 through R1 |

Source: page 1 of the Binder data sheets 77 3505 0000 50706 (cable) and 76 6018 0111 00006-0200 (carrier socket), from [binder-connector.com](https://www.binder-connector.com/). The cable has a male plug, straight, M8 x 1, A-coded, six positions, and mates with the female carrier socket. It has 6 x 0.25 mm² (AWG 24) cores, a PUR jacket and a shield on the plug housing. The 2 m version (-0200) is the shortest listed one: cut it 0.30 m behind the plug. The fixed bending radius is at least 28 mm.

## Schematic

![Schematic of the sensor head: cable, supply filter, ESD clamps with series resistors, and the IIS3DWB](board/schematic.svg)

| Part | Why it is there |
| --- | --- |
| C1, C2 100 nF | One each at VDD and VDD_IO, close to the pins ([IIS3DWB data sheet, page 24](../../../docs/referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=24)). |
| C3 1 µF and R1 4.7 Ω | Cable inductance and low-loss ceramics form a resonant circuit at 430 kHz. Plugged in live without R1, the supply overshoots to 4.9 V by calculation, above the absolute maximum of 4.8 V ([page 9](../../../docs/referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=9)). With R1 it stays at 3.3 V. R1 costs 6 mV at 1.3 mA. |
| RN1 4 x 33 Ω | Terminates MISO at its source: the carrier has a 0 Ω link there and expects the resistor in the head. In the other three lines it limits the ESD current behind D1. ST uses 33 Ω in all four lines as well ([MKI208V1K schematic](../../../docs/referenz/pdf/ST_STEVAL-MKI208V1K_Schaltplaene.pdf)). |
| D1 TPD4E05U06 | ESD clamp of the four signals, 0.5 pF each. The plug is touched by hand at every service. See [ESD](#esd). |
| D2 TPD1E05U06 | The same for the 3.3 V contact. |
| D3 SMF4L200CA, H1 | Leads an ESD pulse from GND through a dowel pin into the metal head. Blocks up to 200 V in both directions, so the head stays insulated even with an ungrounded USB adapter. See [ESD](#esd). |

Unused pins follow the [data sheet, pages 3 and 4](../../../docs/referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=4): pins 2 and 3 to GND, pins 10 and 11 soldered but open. INT1 and INT2 are also open: the INT1 output once caused [SPI faults](../../../docs/diagnostics/spi-fifo-debugging.md), so the firmware reads the FIFO on a timer. INT1 must not be high at power-up, and nothing drives it here.

Left out on purpose:

- **Bulk electrolytic.** The sensor draws 1.3 mA at most, and 1.2 µF covers its peaks.
- **CS pull-up.** The carrier (R31) and the sensor have one.
- **Shield connection in the head.** The braid is cut back and insulated here, so that no ground loop runs through the machine. It ends on the metal shell of the plug. **Carrier Rev A does not ground that shell yet**, because its socket has no shield lead: the shield needs a wire from the socket flange to the GND pad TP5.
- **Ground connection to the metal head.** Solder mask and epoxy insulate the board bottom, and D3 conducts only above 200 V. Measure the insulation before potting with **100 V DC, never more than 200 V**.

## Layout

![Front copper by net with contact numbers, wire colours, measuring axes and the position of the cable jacket](board/layout.svg)

- The sensor sits on the axis of the stud, so tilting of the head adds as little as possible to the signal. The floor is thinnest there, 0.8 mm over the thread hole, see [stress from the screw joint](#stress-from-the-screw-joint). No track or via runs under it on the top layer, and its lands are 0.1 mm larger than the package pads, as ST asks ([ST TN0018](https://www.st.com/resource/en/technical_note/tn0018-surface-mounting-guidelines-for-mems-sensors-in-an-lga-package-stmicroelectronics.pdf), sections 3.1, 3.7 and 3.9).
- The mask opening of the sensor lands is 0.05 mm larger than the land. ST asks for 0.1 mm (section 3.7). With 0.35 mm lands at 0.5 mm pitch that leaves a mask web of 0.05 mm, which most board makers cannot produce. The chosen value leaves 0.10 mm. One common opening for all lands was rejected, because solder could then flow between them.
- Two dowel pins in the head place and turn the board through the round hole H1 and the slot H2, see [alignment](#alignment).
- D1 has two vias to the ground plane. The one beside pad 8 has a **0.2 mm drill** in a 0.45 mm pad: a larger one does not fit between the clock and data tracks. Its copper overlaps the solder pad by 0.06 mm, and an open hole could draw off the solder. See the [fabrication notes](#fabrication-notes).
- The six solder pads of 1.5 x 1.0 mm sit opposite the cable exit. The cores bend over the sensor in a gentle arc instead of a tight U-turn.
- Signals run straight from the pad through D1 and RN1 into the sensor, 9 mm of copper at most, over the closed ground plane.
- Numbers, colour codes, axes, pin 1 and the corners of the cap are on the silkscreen. The cap has 0.2 mm to the nearest solder land and 0.3 mm to the sensor.

![Render of the finished board](renders/board.jpg)

### Fabrication notes

The same notes are in the board file on the layer `Cmts.User`.

1. Fill the 0.45/0.2 mm via beside pad 8 of D1 with resin and cover it (IPC-4761 type VI). If the board maker cannot do this, check that joint on every board. Pad 3 of D1 carries the same ground, so an open pad 8 costs protection but not function.
2. Finished holes: H1 plated 1.10 mm, slot H2 not plated 1.10 x 1.40 mm, both ±0.08 mm.
3. Keep the 0.10 mm mask webs between the sensor lands.
4. FR4 1.0 mm, ENIG, all other vias covered with solder mask on both sides.

### Rules for carrier and firmware

- **Set the SPI clock to 4 MHz with the head** (`spi clock 4` in the shell). The firmware default is 5 MHz.
- **Switch the head and the SD NAND together.** Both share SCK, MOSI and MISO, but the carrier switches their supplies separately. SD traffic with an unpowered head pushes current through the sensor inputs, which may exceed VDD_IO by 0.3 V at most ([page 9](../../../docs/referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=9)). See the [circuit review](../verification/README.md#circuit-review-of-2026-12-22).
- **Turn off I²C in the sensor first.** With CS high its I²C port listens on the shared lines, and SD traffic can look like an address ([page 4](../../../docs/referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=4)). Set `I2C_disable` in `CTRL4_C` (`0x13`) as the first write after power-up. The firmware sets it at every start and reads it back ([iis3dwb.cpp](../../../main/iis3dwb.cpp)).

## Head and cable

![Section through the cable axis with dimensions](mechanics/section.svg)

The [drawing](mechanics/drawing.svg) and the STEP files of the [head](mechanics/head.step), [clip](mechanics/clip.step), [cap](mechanics/cap.step), [press tool](mechanics/press-tool.step) and [assembly](mechanics/assembly.step) come from one parametric model, [head.py](tools/head.py), with all dimensions in [params.py](tools/params.py).

- **Aluminium EN AW-6082.** 12 g complete. The same head in stainless steel weighs 32 g and loads the magnet more. Anodise it if needed, but keep the seating face bare.
- **Strain relief.** A U-shaped sheet clip is pushed over the jacket from above and bears on the pocket wall beside the slot. The jacket reaches 3.4 mm into the pocket. Potting then locks both.
- **Cap over the sensor.** ST warns that epoxy on a MEMS package causes high stress (TN0018, figure 10 and page 24). A printed cap keeps the potting off the sensor and leaves air around it. Do not fill it with silicone: enclosed silicone expands more than the epoxy around it and would press on the package.
- **Hard potting above the board.** A soft compound would be kinder to the parts, but a 7 mm layer of it has shear resonances near 1 kHz, inside the measuring band.

![Open head from above with the cap over the sensor, the six cores and the clip on the cable jacket](renders/head-open.jpg)

### Alignment

The pocket is 2 mm wider than the board, and a board turned by 3° gives 5 % cross-axis error between X and Y. Two dowel pins ISO 2338 1 m6 x 4 in the pocket floor, 10.0 mm apart, place the board. They end 0.15 mm below its top. H1 is a round hole. H2 is a slot that points at H1, so the board drops over both pins in every tolerance case: the smallest play is 0.01 mm across and 0.16 mm along the slot, against 0.12 mm of position error.

| Contribution | Rotation | Cross-axis error |
| --- | --- | --- |
| Free play of pins and holes, all tolerances at their worst | 1.8° | 3.2 % |
| Sensor on its lands after reflow | About 1°, assumed | 1.7 % |

Drilled holes lie more precisely to the copper than the routed board edge. A smaller pocket step or a flat on the board would depend on that edge and allow about 2.8°. For better values, measure the head on the shaker and correct the axes in software.

### Stress from the screw joint

ST recommends more than 2 mm between the sensor and screw holes (TN0018, section 3.2). Here the thread hole lies below the sensor. [strain.py](tools/strain.py) estimates what reaches the top of the board when the head is tightened with 1.5 N·m. **Read the values as an order of magnitude of 100 µm/m, not as exact results**: the same torque can give half or twice the preload, and friction and glue stiffness are assumed. ST expects a negligible change of the output up to 500 µm/m (section 3.4), so even twice the calculated strain stays at half of that.

| Variant | Strain at the sensor, about | Price |
| --- | --- | --- |
| **0.8 mm floor, sensor on the axis** | **120 µm/m** | **Default** |
| 1.2 mm floor | 100 µm/m | 0.4 mm higher |
| 1.6 mm floor | 90 µm/m | 0.8 mm higher |
| 2.4 mm floor | 75 µm/m | 1.6 mm higher |
| 0.8 mm floor, sensor 4.9 mm off the axis | 85 µm/m | Sensor off the stud axis, no room for the cap |

- **The sensor stays on the axis.** Moving it saves about a third of the strain, less than the preload scatters, and adds the tilting of the head to the signal.
- **The floor stays at 0.8 mm for now.** How far the resting value shifts can only be measured. If the first head exceeds the limit, set `WEB` to 1.6 in `params.py`.
- **Limit for each remount: 20 mg** per axis between the resting value before and after tightening, at the same temperature and orientation. This is a project limit, not a data sheet value. The data sheet gives ±60 mg typical offset and ±1 mg/°C drift. Above the limit, loosen the head, clean both faces and repeat.

### Stud length

The manufacturer's public listing gives thread, hexagon, height and holding force, but not the stud length. One reseller describes the 080A27 with a tapped hole instead of a stud. The part at hand has a stud, so **check the order code before buying more**. **4.0 mm is an estimate by eye.** The thread hole is 4.7 mm deep with a flat bottom, and 0.8 mm of metal stays closed towards the pocket.

| Stud | Head height | Note |
| --- | --- | --- |
| 3.5 mm | 13.5 mm | Fits the default head, 2.9 mm of thread engaged |
| **4.0 mm** | **13.5 mm** | **Default, 3.4 mm engaged, 0.7 mm free below the tip** |
| up to 4.3 mm | 13.5 mm | Limit of the default head |
| 5.0 mm | 14.45 mm | Set `STUD` in `params.py` and rebuild |
| 6.0 mm | 15.45 mm | |
| 7.0 mm | 16.45 mm | |

A stud longer than 4.3 mm would bottom out before the hexagon faces seat. The joint would then be soft and the measurement wrong without any visible sign. Shortening the stud is possible, but keep heat and chips away from the magnet.

## Verification

| Check | Result | Report |
| --- | --- | --- |
| ERC, DRC with schematic parity, KiCad 8.0.9 | 0 errors, 0 warnings, 0 unconnected | `build.ps1` |
| ERC, DRC and schematic parity, KiCad 10.0.8 | 0 violations | by hand |
| Net list against the pads, U1 against the data sheet, P4 contact by contact | All pads, 14 sensor pins and 6 of 6 contacts match. Nothing but D3 and pin H1 is on the net HEAD | [check.json](verification/check.json) |
| Land pattern and pin 1 | 0.0 µm from the positions on [page 49](../../../docs/referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=49) | [check.json](verification/check.json) |
| Manufacturing | 0.20 mm track, 0.15 mm gap, 0.10 mm mask web, 0.30 mm drill and one via with 0.20 mm. Limits are general two-layer values: confirm them with the board maker | [check.json](verification/check.json) |
| Independent review against the data sheets | No wrong net, pin or footprint. Its remarks on cap clearance, spacing at the solder pads, shield, assembly order and mounting are worked in | |
| Pins and slot | The board drops over both pins, at most 1.8° of rotation | [check.json](verification/check.json) |
| Strain from tightening | Order of 100 µm/m at the sensor, ST limit 500 µm/m | [strain.json](verification/strain.json) |
| Fit | No overlap except the clip, which squeezes the jacket by 0.3 mm on each side. The press tool stays clear of pads, parts and cores with 0.26 mm of play | [fit.json](verification/fit.json) |

### Signal integrity

![Simulated edges of SCK, MOSI and MISO at both ends of the cable](verification/waveforms.svg)

[spi_cable.py](tools/spi_cable.py) combines the routed carrier copper and the solver of the [carrier study](../verification/signal-integrity.md) with a field solution of the cable cross-section and the head copper. The cable comes out at 54 to 59 Ω and 1.6 ns for 0.30 m.

| Clock | Read margin, ideal controller | Read margin, slow controller | Verdict |
| --- | --- | --- | --- |
| 1 MHz | 439 ns | 404 ns | Good for bring-up. Too slow for the full data stream of 1.5 Mbit/s |
| **4 MHz** | **64 ns** | **29 ns** | **Recommended. The full data stream takes 37 % of the bus time** |
| 5 MHz | 39 ns | 4 ns | Works, but the slow case has almost no reserve |
| 10 MHz | −11 ns | −46 ns | Read data comes after the sampling edge |

**4 MHz (80 MHz / 20) is the remedy for the small reserve at 5 MHz**, and it needs no code change. The input delay of the SPI driver does not help on the ESP32-S3: in ESP-IDF 6.0.2 the function behind it is empty, the later sampling point is rejected, and dummy bits work only in half duplex.

A longer low phase with `duty_cycle_pos = 96` would give 5 MHz the same reserve on paper. **It is not verified and not a remedy yet**: the driver then writes 5 into `clkcnt_h`, while the register description of the ESP32-S3 (`spi_struct.h`) asks for 7 at this divider. Use it only after an oscilloscope shows a clean clock.

The sensor itself takes up to 50 ns to output a bit. This limits reading at 10 MHz, not the cable. Writing would work.

- **Edges.** No overshoot with the 82 Ω of the carrier. SCK rises without falling back, so it cannot clock twice.
- **Crosstalk.** At most 0.57 V on a quiet clock or select line in the worst core order without any help from the shield. The limit is 0.99 V.
- **Spread.** Core diameters of 1.10 to 1.35 mm and a denser filler change the 5 MHz margin by less than 2 ns.

The core diameter, core order and filler of the cable are not in the data sheet. They are assumptions.

### ESD

The case is an 8 kV contact discharge (IEC 61000-4-2, 30 A) into the open plug, with the head on a grounded machine. Nothing has been tested yet.

| Step | Calculated | Limit |
| --- | --- | --- |
| Sensor pin behind D1 and 33 Ω, clamp voltage only | 0.9 A | 1.3 A, the peak of its 2 kV HBM rating |
| The same on the rising edge, about 1 ns, with 0.5 nH to the ground plane | At most 1.4 A | 1.3 A, but that rating lasts about 150 ns |
| Rising edge with a single via, as in the first draft | At most 2.2 A | |
| Board to head without D3: 36 pF take little of the charge | 6.5 kV | Glue and mask break down at about 2.4 kV |
| Board to head with D3 | 324 V at 1.2 A, below 2.2 kV at 30 A | Same 2.4 kV |

Without D3 the pulse would punch through the glue at an unknown place. The damage stays invisible and can later connect GND to the machine. The alternatives were rejected:

- **Accept it and test the insulation after every ESD test.** A discharge in service goes unnoticed.
- **1 MΩ with 10 nF.** It holds the voltage near 120 V, but couples the noise of frequency inverters into GND over 100 times more strongly than glue and D3 do, and it hides insulation faults.
- **Bare spark gap in the copper.** The potting fills it.

The 30 A value is an upper bound: it uses the slope of the data sheet's 10/1000 µs pulse, which includes heating. The reserve to the glue is small in that case, and the strength of the glue is itself assumed. The ESD test on a scrap head must confirm it.

**USB adapter without protective earth.** Such an adapter lets the board GND float at about half the mains voltage: 115 V AC, 163 V peak, or 179 V peak at 253 V mains. D3 must not conduct then.

| Solution | Data sheet | Decision |
| --- | --- | --- |
| **SMF4L200CA**, bidirectional suppressor diode, 3.8 x 1.9 mm | Blocks 200 V, breakdown 224 to 248 V, clamps 324 V at 1.2 A, ±30 kV contact discharge, about 33 pF, 1 µA at most ([Diodes DS43394](https://www.diodes.com/part/view/SMF4L200CA)) | **Chosen.** Works without any rule for the operator |
| Gas discharge tube B32-230 (Brightking), 3.2 x 1.6 mm | 230 V ±30 %, so it can fire at 161 V. 950 V at 1 kV/µs, no value for the much faster ESD edge | Rejected. A 300 V type would block, but its ESD behaviour stays unknown |
| PGB1010603MR (first choice) with the rule "battery or grounded supply on the machine" | 24 V DC | Rejected. The node is set up over USB, so the rule would be broken |

- **Machine and metal head:** about 2.5 µA at 50 Hz through the 69 pF of glue and D3, plus 1 µA of leakage at most. Nobody feels that.
- **Person touching the board GND or the plug:** the touch current of the adapter itself, commonly limited to 0.25 mA. The head does not change it.
- **Adapter that reaches the full 230 V:** D3 conducts at the voltage peaks. The adapter limits the current, and at 0.25 mA D3 heats up by less than 0.1 W of its 1 W.

### Stiffness

| Mode | Estimate |
| --- | --- |
| Board on its 0.1 mm glue layer | 119 kHz sideways, 247 kHz along Z, with a soft epoxy of 1 GPa |
| Board over an 8 mm bubble in the glue | 96 kHz |
| Board glued only at the rim | 7 to 15 kHz: too close to the 6 kHz band. **Glue the full face** |

The board is not the limit, the magnet is. Head and base weigh 29 g if the base is solid steel. For a contact resonance above 6 kHz the magnet needs a contact stiffness above 41 N/µm, and its real value is unknown. Compare magnet, screw and glue on the shaker before using the band above 2 kHz. With 54 N of holding force the head lifts off at 191 g and slips sideways at about 29 g with a friction coefficient of 0.15.

## Assembly

1. Press the two pins into the head: they must stand 0.95 mm above the pocket floor. Reflow the top side of the board. Do not clean the board with ultrasound: it can damage the sensor.
2. Glue the cap over the sensor, inside the four corner marks, with a thin closed bead. No resin may creep under it.
3. Cut the cable 0.30 m behind the plug. Strip 13 mm of jacket, cut the braid 0.6 mm behind the jacket end and insulate it. Trim the cores to 9.7 mm (contacts 4 and 6), 11.3 mm (2 and 5), 11.9 mm (1) and 12.3 mm (3). Strip 1.7 mm of each and tin it.
4. Solder the cores **by contact number**. Ring out all six contacts from plug to pad and test neighbouring pads for shorts.
5. Plug the head into the carrier and read `WHO_AM_I` (`0x7B`). Record the self-test and the resting value of all three axes.
6. Degrease the pocket. Mix 0.1 mm glass beads into a hard epoxy, so that the board cannot touch the metal, and spread it over the full floor, but keep it out of the hole of pin H1. Lower the board over both pins and press it flat with the [slotted tool](mechanics/press-tool.svg), **never on the cap**. Let it cure. Then cover pad 4 with polyimide tape, because GND is only 0.35 mm away from it, and fill the gap around pin H1 with conductive epoxy, without touching GND. Remove the tape.

   ![Press tool with three feet on the free rim of the board and a slot for the cable](mechanics/press-tool.svg)

7. Check with **100 V DC, never more than 200 V,** that the head has more than 100 MΩ to GND and to the braid. Check that pin H1 and its pad are connected to the head.
8. Lay the cable into the slot and push the clip over the jacket. Repeat the readings of step 5. A shifted resting value shows stress in the board.
9. Close the slot with tape and fill with a low-shrinkage hard epoxy to 0.2 mm below the rim. Cure at room temperature. Repeat the readings.
10. **Put the magnet base on the machine first, then screw the head onto it.** Never let the magnet snap on with the head attached: the shock can exceed the 10,000 g the sensor survives. To move the complete head, tilt it on and off over one edge.
11. Tighten with about 1.5 N·m, an assumed value, and hold the base at its hexagon. Fix the cable to the machine 5 to 10 cm behind the head.
12. **Required at every mounting and remount:** record the resting value of all three axes before and after tightening. Release the measuring point only if each axis shifts by less than 20 mg, see [stress from the screw joint](#stress-from-the-screw-joint).

## Bill of materials

| Ref | Part | Quantity |
| --- | --- | --- |
| U1 | STMicroelectronics IIS3DWBTR | 1 |
| D1 | Texas Instruments TPD4E05U06DQAR | 1 |
| D2 | Texas Instruments TPD1E05U06DYAR | 1 |
| D3 | Diodes Incorporated SMF4L200CA-7 | 1 |
| RN1 | Panasonic EXB-28V330JX, 4 x 33 Ω | 1 |
| R1 | Yageo RC0603FR-074R7L, 4.7 Ω | 1 |
| C1, C2 | Murata GRM155R71C104KA88D, 100 nF | 2 |
| C3 | Murata GRM188R71C105KE15D, 1 µF | 1 |
| J1 | Binder 77 3505 0000 50706-0200 | 1 |
| H1, H2 | Dowel pin ISO 2338 1 m6 x 4, stainless steel | 2 |
| | Head, clip, cap and press tool from the drawing and STEP files | 1 each |
| | PCB Piezotronics 080A27 | 1 |

## Open points

- **Measure the stud length** with a caliper before machining, and its thread and undercut with it.
- Choose the two epoxies. Compare the resting value and self-test before and after potting on the first head, also at −20 and +60 °C.
- Measure the real core diameter of the cable. The model assumes 1.25 mm.
- Pull test of the clip. The model shows the shape, not the holding force.
- Test SPI at 1, 4 and 5 MHz over the real cable with SD access running.
- Compare the head on the magnet, screwed and glued on the shaker up to 6 kHz.
- Measure the shift of the resting value on the first head and correct the limit of 20 mg. Decide on the 1.6 mm floor then.
- ESD test on a scrap head: 8 kV into every contact of the open plug, then insulation and self-test.
- Confirm mask web, the filled via with 0.2 mm drill, 0.8 mm text and the round outline with the board maker. Boards this small are normally delivered in a panel.
- The connector side is rated for −25 to 85 °C.
- For the carrier: ground the socket flange, and note beside P4 that the printed colours belong to the socket leads. The row spacing of its D2 footprint is 0.77 mm, while the TI land pattern has 0.835 mm.

## Rebuild

```powershell
powershell -ExecutionPolicy Bypass -File hardware/v1/sensor-head/tools/build.ps1
.venv\Scripts\python.exe hardware/v1/sensor-head/tools/render.py
```

`build.ps1` writes the board, runs all checks and exports drawing, STEP files and figures in a few minutes. `-Quick` stops after the board. Change dimensions in [params.py](tools/params.py) and the circuit in [board.py](tools/board.py), not in the generated files. The project stays in KiCad 8 format for the company's Altium import.
