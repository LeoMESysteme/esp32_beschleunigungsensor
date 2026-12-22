# External sensor head Rev A

[Carrier](../README.md) · [Schematic PDF](board/sensor-head.pdf) · [BOM](board/bom.csv) · [Head drawing](mechanics/drawing.svg) · [Verification](#verification) · [Open points](#open-points)

A round 14 mm board with the ST **IIS3DWB** vibration sensor, glued into a hexagonal aluminium head. The head screws onto the magnet base **PCB Piezotronics 080A27**. A ready-made Binder M8 cable of at most 30 cm connects it to the [carrier port P4](../README.md#shared-sensor-port-p4) over 4-wire SPI. **Engineering draft: nothing has been ordered, built or measured. Measure the stud of the magnet base before machining the head.**

![Cutaway of the sensor head on the magnet base. The board with the sensor sits on the pocket floor above the threaded stud, six cores run from the cable to the solder pads](renders/section.jpg)

| Property | Value |
| --- | --- |
| Board | Ø 14 mm, 1.0 mm FR4, 2 layers, parts on top only, bottom is one ground plane |
| Head | Hexagon 22 mm, 13.5 mm high, pocket Ø 16 mm, 12 g complete, 20.4 mm high with the magnet base |
| Cable | Binder 77 3505 0000 50706-0200, Ø 5.6 mm, cut to 0.30 m |
| SPI clock | Up to 5 MHz by calculation. 10 MHz is too fast for reading, see [signal integrity](#signal-integrity) |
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
| D1 TPD4E05U06 | ESD clamp of the four signals, 0.5 pF each. An 8 kV contact discharge leaves at most 0.9 A for a sensor pin. Its 2 kV HBM rating corresponds to 1.3 A. The plug is touched by hand at every service. |
| D2 TPD1E05U06 | The same for the 3.3 V contact. |

Unused pins follow the [data sheet, pages 3 and 4](../../../docs/referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=4): pins 2 and 3 to GND, pins 10 and 11 soldered but open. INT1 and INT2 are also open: the INT1 output once caused [SPI faults](../../../docs/diagnostics/spi-fifo-debugging.md), so the firmware reads the FIFO on a timer. INT1 must not be high at power-up, and nothing drives it here.

Left out on purpose:

- **Bulk electrolytic.** The sensor draws 1.3 mA at most, and 1.2 µF covers its peaks.
- **CS pull-up.** The carrier (R31) and the sensor have one.
- **Shield connection in the head.** The braid is cut back and insulated here, so that no ground loop runs through the machine. It ends on the metal shell of the plug. **Carrier Rev A does not ground that shell yet**, because its socket has no shield lead: the shield needs a wire from the socket flange to the GND pad TP5.
- **Ground to the metal head.** The board bottom is insulated by solder mask and epoxy. Measure the insulation before potting.

## Layout

![Front copper by net with contact numbers, wire colours, measuring axes and the position of the cable jacket](board/layout.svg)

- The sensor sits on the axis of the stud, so tilting of the head adds as little as possible to the signal. The floor is thinnest there, 0.8 mm over the thread hole: compare the resting values before and after tightening. No track or via runs under it on the top layer, and its lands are 0.1 mm larger than the package pads ([ST TN0018](https://www.st.com/resource/en/technical_note/tn0018-surface-mounting-guidelines-for-mems-sensors-in-an-lga-package-stmicroelectronics.pdf), sections 3.1, 3.7 and 3.9).
- The six solder pads of 1.5 x 1.0 mm sit opposite the cable exit. The cores bend over the sensor in a gentle arc instead of a tight U-turn.
- Signals run straight from the pad through D1 and RN1 into the sensor, 9 mm of copper at most, over the closed ground plane.
- Numbers, colour codes, axes, pin 1 and the corners of the cap are on the silkscreen. The cap has 0.2 mm to the nearest solder land and 0.3 mm to the sensor.

![Render of the finished board](renders/board.jpg)

### Rules for carrier and firmware

- **Switch the head and the SD NAND together.** Both share SCK, MOSI and MISO, but the carrier switches their supplies separately. SD traffic with an unpowered head pushes current through the sensor inputs, which may exceed VDD_IO by 0.3 V at most ([page 9](../../../docs/referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=9)). See the [circuit review](../verification/README.md#circuit-review-of-2026-12-22).
- **Turn off I²C in the sensor first.** With CS high its I²C port listens on the shared lines, and SD traffic can look like an address ([page 4](../../../docs/referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=4)). Set `I2C_disable` in `CTRL4_C` (`0x13`) as the first write after power-up. The firmware does not do this yet.

## Head and cable

![Section through the cable axis with dimensions](mechanics/section.svg)

The [drawing](mechanics/drawing.svg) and the STEP files of the [head](mechanics/head.step), [clip](mechanics/clip.step), [cap](mechanics/cap.step) and [assembly](mechanics/assembly.step) come from one parametric model, [head.py](tools/head.py), with all dimensions in [params.py](tools/params.py).

- **Aluminium EN AW-6082.** 12 g complete. The same head in stainless steel weighs 32 g and loads the magnet more. Anodise it if needed, but keep the seating face bare.
- **Strain relief.** A U-shaped sheet clip is pushed over the jacket from above and bears on the pocket wall beside the slot. The jacket reaches 3.4 mm into the pocket. Potting then locks both.
- **Cap over the sensor.** ST warns that epoxy on a MEMS package causes high stress (TN0018, figure 10 and page 24). A printed cap keeps the potting off the sensor and leaves air around it. Do not fill it with silicone: enclosed silicone expands more than the epoxy around it and would press on the package.
- **Hard potting above the board.** A soft compound would be kinder to the parts, but a 7 mm layer of it has shear resonances near 1 kHz, inside the measuring band.

![Open head from above with the cap over the sensor, the six cores and the clip on the cable jacket](renders/head-open.jpg)

### Stud length

The manufacturer's public listing gives thread, hexagon, height and holding force, but not the stud length. **4.0 mm is an estimate by eye.** The thread hole is 4.7 mm deep with a flat bottom, and 0.8 mm of metal stays closed towards the pocket.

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
| ERC and DRC, KiCad 10.0.8 | 0 violations. Parity lists nine missing `Manufacturer` fields in footprints, a text field only | by hand |
| Net list against the pads, U1 against the data sheet, P4 contact by contact | 48 pads, 14 pins and 6 of 6 contacts match | [check.json](verification/check.json) |
| Land pattern and pin 1 | 0.0 µm from the positions on [page 49](../../../docs/referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=49) | [check.json](verification/check.json) |
| Manufacturing | 0.20 mm track, 0.15 mm gap, 0.30 mm drill, 0.10 mm mask web. Limits are general two-layer values: confirm them with the board maker | [check.json](verification/check.json) |
| Independent review against the data sheets | No wrong net, pin or footprint. Its remarks on cap clearance, spacing at the solder pads, shield, assembly order and mounting are worked in | |
| Fit | No overlap except the clip, which squeezes the jacket by 0.3 mm on each side | [fit.json](verification/fit.json) |

### Signal integrity

![Simulated edges of SCK, MOSI and MISO at both ends of the cable](verification/waveforms.svg)

[spi_cable.py](tools/spi_cable.py) combines the routed carrier copper and the solver of the [carrier study](../verification/signal-integrity.md) with a field solution of the cable cross-section and the head copper. The cable comes out at 54 to 59 Ω and 1.6 ns for 0.30 m.

| Clock | Read margin, ideal controller | Read margin, slow controller | Verdict |
| --- | --- | --- | --- |
| 1 MHz | 439 ns | 404 ns | Good for bring-up. Too slow for the full data stream of 1.5 Mbit/s |
| 5 MHz | 39 ns | 4 ns | Works. The slow case has little reserve: set the input delay in the SPI driver and test it |
| 10 MHz | −11 ns | −46 ns | Read data comes after the sampling edge |

The sensor itself takes up to 50 ns to output a bit. This limits reading at 10 MHz, not the cable. Writing would work.

- **Edges.** No overshoot with the 82 Ω of the carrier. SCK rises without falling back, so it cannot clock twice.
- **Crosstalk.** At most 0.57 V on a quiet clock or select line in the worst core order without any help from the shield. The limit is 0.99 V.
- **Spread.** Core diameters of 1.10 to 1.35 mm and a denser filler change the 5 MHz margin by less than 2 ns.

The core diameter, core order and filler of the cable are not in the data sheet. They are assumptions.

### Stiffness

| Mode | Estimate |
| --- | --- |
| Board on its 0.1 mm glue layer | 119 kHz sideways, 247 kHz along Z, with a soft epoxy of 1 GPa |
| Board over an 8 mm bubble in the glue | 96 kHz |
| Board glued only at the rim | 7 to 15 kHz: too close to the 6 kHz band. **Glue the full face** |

The board is not the limit, the magnet is. Head and base weigh 29 g if the base is solid steel. For a contact resonance above 6 kHz the magnet needs a contact stiffness above 41 N/µm, and its real value is unknown. Compare magnet, screw and glue on the shaker before using the band above 2 kHz. With 54 N of holding force the head lifts off at 191 g and slips sideways at about 29 g with a friction coefficient of 0.15.

## Assembly

1. Reflow the top side. Do not clean the board with ultrasound: it can damage the sensor.
2. Glue the cap over the sensor, inside the four corner marks, with a thin closed bead. No resin may creep under it.
3. Cut the cable 0.30 m behind the plug. Strip 13 mm of jacket, cut the braid 0.6 mm behind the jacket end and insulate it. Trim the cores to 9.7 mm (contacts 4 and 6), 11.3 mm (2 and 5), 11.9 mm (1) and 12.3 mm (3). Strip 1.7 mm of each and tin it.
4. Solder the cores **by contact number**. Ring out all six contacts from plug to pad and test neighbouring pads for shorts.
5. Plug the head into the carrier and read `WHO_AM_I` (`0x7B`). Record the self-test and the resting value of all three axes.
6. Degrease the pocket. Mix 0.1 mm glass beads into a hard epoxy, so that the board cannot touch the metal, and spread it over the full floor. Press the board flat **on its rim with a ring-shaped tool, never on the cap**, and let it cure.
7. Check that the head has no contact to GND or to the braid.
8. Lay the cable into the slot and push the clip over the jacket. Repeat the readings of step 5. A shifted resting value shows stress in the board.
9. Close the slot with tape and fill with a low-shrinkage hard epoxy to 0.2 mm below the rim. Cure at room temperature. Repeat the readings.
10. **Put the magnet base on the machine first, then screw the head onto it.** Never let the magnet snap on with the head attached: the shock can exceed the 10,000 g the sensor survives. To move the complete head, tilt it on and off over one edge.
11. Tighten with about 1.5 N·m, an assumed value, and hold the base at its hexagon. Repeat the readings. Fix the cable to the machine 5 to 10 cm behind the head.

## Bill of materials

| Ref | Part | Quantity |
| --- | --- | --- |
| U1 | STMicroelectronics IIS3DWBTR | 1 |
| D1 | Texas Instruments TPD4E05U06DQAR | 1 |
| D2 | Texas Instruments TPD1E05U06DYAR | 1 |
| RN1 | Panasonic EXB-28V330JX, 4 x 33 Ω | 1 |
| R1 | Yageo RC0603FR-074R7L, 4.7 Ω | 1 |
| C1, C2 | Murata GRM155R71C104KA88D, 100 nF | 2 |
| C3 | Murata GRM188R71C105KE15D, 1 µF | 1 |
| J1 | Binder 77 3505 0000 50706-0200 | 1 |
| | Head, clip and cap from the drawing and STEP files | 1 each |
| | PCB Piezotronics 080A27 | 1 |

## Open points

- **Measure the stud length** with a caliper before machining, and its thread and undercut with it.
- Choose the two epoxies. Compare the resting value and self-test before and after potting on the first head, also at −20 and +60 °C.
- Measure the real core diameter of the cable. The model assumes 1.25 mm.
- Pull test of the clip. The model shows the shape, not the holding force.
- Test SPI at 1 and 5 MHz over the real cable with SD access running.
- Compare the head on the magnet, screwed and glued on the shaker up to 6 kHz.
- Confirm mask web, 0.8 mm text and the round outline with the board maker. Boards this small are normally delivered in a panel.
- The connector side is rated for −25 to 85 °C.
- For the carrier: ground the socket flange, and note beside P4 that the printed colours belong to the socket leads. The row spacing of its D2 footprint is 0.77 mm, while the TI land pattern has 0.835 mm.

## Rebuild

```powershell
powershell -ExecutionPolicy Bypass -File hardware/v1/sensor-head/tools/build.ps1
.venv\Scripts\python.exe hardware/v1/sensor-head/tools/render.py
```

`build.ps1` writes the board, runs all checks and exports drawing, STEP files and figures in about 8 minutes. `-Quick` stops after the board. Change dimensions in [params.py](tools/params.py) and the circuit in [board.py](tools/board.py), not in the generated files. The project stays in KiCad 8 format for the company's Altium import.
