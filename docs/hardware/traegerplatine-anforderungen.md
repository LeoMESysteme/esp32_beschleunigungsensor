# Carrier board Rev A: requirements

[Project overview](../../README.md) · [Carrier Rev A, the current design](../../hardware/v1/README.md) · [Wiring](verdrahtung.md) · [XIAO pinout](xiao-esp32s3-pinout.md) · [Wiring diagrams](anschlussbilder.md)

This page is the first brief for a carrier board, written on 2026-12-18. It asked for a plug-in replacement of today's bench wiring: the XIAO in a socket and ST's sensor board on its ribbon cable. That board was never drawn.

> [!NOTE] Superseded, kept as history
> The project then went for an own sensor node in an enclosure. Its board has the same name but is a different design: [carrier Rev A](../../hardware/v1/README.md). Use this page only for the reasons behind early choices and for facts about the ST sensor board (section 4). Where it says "Rev A", it means the board of this brief. Items marked **verify** were never confirmed here.

| Requirement of this page | What the current carrier Rev A does |
| --- | --- |
| XIAO on socket strips, replaceable | XIAO soldered to the board |
| Sensor on ST's 12-wire ribbon cable, connector `J_SENS` | External sensor head on a six-wire M8 cable, contacts of [P4](../../hardware/v1/README.md#shared-sensor-port-p4) |
| Firmware runs without changes: CS, SCK, MISO, MOSI on GPIO4, 7, 8, 9 | Same four GPIOs. The sensor supply is switched by an I/O expander, which the firmware does not control yet |
| INT1 and INT2 on solder jumpers | No interrupt lines to the sensor |
| Supply from USB only, no battery | USB on the bench, and a battery path behind the open link R1 |
| Qwiic connector for I²C sensors | None. I²C serves the I/O expander |
| GPIO1, 2 and 3 for jumpers and a second chip select | Speed inputs A and B, battery voltage |
| UART0 on a debug header | Kept, as P5 |
| Series resistors 22 Ω at the XIAO | 82 Ω for the longer cable, from a [simulation](../../hardware/v1/verification/README.md#spi-and-power-estimates) |
| Two layers, parts on top only | Four layers, parts on both sides |

## 1. Purpose

A small carrier PCB that:

1. takes a **Seeed XIAO ESP32S3** plugged in (socketed, replaceable),
2. connects the **STEVAL-MKI208V1** IIS3DWB sensor board **directly with ST's 12-wire ribbon cable**, so the STEVAL-MKIGIBV2 adapter (green DIL24 board) and the jumper wires are no longer needed,
3. stays open for other sensors (I2C via Qwiic, a second SPI device) and later for an own sensor head with the bare IIS3DWB,
4. is powered from **USB only** (XIAO USB-C, 5 V VBUS, XIAO's own 3.3 V regulator).

The existing firmware must run **without changes** on Rev A. Pin assignment therefore follows the firmware (section 3).

## 2. Fixed decisions

| Topic | Decision | Reason |
| --- | --- | --- |
| MCU | XIAO ESP32S3 on two 1×7 2.54 mm socket strips | Proven in this project; replaceable |
| Supply | USB-C of the XIAO only. No own input stage, no battery | Decided on 2026-12-18 |
| Sensor supply | 3.3 V from the XIAO `3V3` pad, filtered locally. VDD and VDDIO on the same rail | [Wiring](verdrahtung.md) |
| 5 V | `VBUS` is **not** routed anywhere except one test point | Keep 5 V away from the sensor supply and signal pins |
| Sensor location | Separate, on the ribbon cable | Decided on 2026-12-18 |
| Sensor connector | Pin-compatible with ST `J1` of the STEVAL-MKI208V1 | Original ST cable fits; own sensor head later uses the same connector |
| SPI | `SPI2_HOST`, mode 0, 1–10 MHz, today 5 MHz | Firmware default, sensor maximum 10 MHz |
| USB pins | GPIO19 and GPIO20 stay with USB | XIAO native USB |

## 3. Pin assignment

XIAO pad numbering: component side up, USB-C at the top, `D0`–`D6` on the left, `VBUS`, `GND`, `3V3`, `D10`–`D7` on the right ([pinout](xiao-esp32s3-pinout.md)). **Verify** the pad-to-GPIO map against the [XIAO schematic](../referenz/pdf/Seeed_XIAO_ESP32S3_Schaltplan.pdf) before the layout.

| XIAO pad | GPIO | Rev A use | Fixed or optional |
| --- | --- | --- | --- |
| `D3` | 4 | Sensor CS (active low) | Fixed, firmware |
| `D8` | 7 | SPI SCK | Fixed, firmware |
| `D9` | 8 | SPI MISO (sensor → XIAO) | Fixed, firmware |
| `D10` | 9 | SPI MOSI | Fixed, firmware |
| `D1` | 2 | Sensor INT1, through solder jumper **JP_INT1, open by default** | Optional. Firmware keeps GPIO2 as input without pull-up and turns the sensor's INT1 output off ([why](../firmware/datenpfad-und-verarbeitung.md#why-int1-is-off)) |
| `D0` | 1 | Sensor INT2 through solder jumper **JP_INT2, open**; alternative: second CS | Optional |
| `D2` | 3 | Second SPI CS (`CS2`) for a second SPI device, through jumper | Optional. GPIO3 is a strapping pin of the ESP32-S3 (JTAG source): **verify** that a pull-up or external device on it cannot change boot behaviour |
| `D4` | 5 | I2C SDA (Qwiic) | Optional, default I2C pins of the XIAO |
| `D5` | 6 | I2C SCL (Qwiic) | Optional |
| `D6` | 43 | UART0 TX, firmware logs | Fixed: to the debug header |
| `D7` | 44 | UART0 RX | Fixed: to the debug header |
| `3V3` | – | Sensor and Qwiic supply (filtered) | Fixed |
| `GND` | – | Ground | Fixed |
| `VBUS` | – | Test point only | Fixed |

No free pad remains after this. More sensors need I2C devices or an I/O expander on I2C.

## 4. Sensor connector (replaces the MKIGIBV2)

### 4.1 What the sensor board has (facts from ST)

From the [ST schematic, sheet 1](../referenz/pdf/ST_STEVAL-MKI208V1K_Schaltplaene.pdf#page=1) and the [ST bill of materials, tables 1 and 2](../referenz/pdf/ST_STEVAL-MKI208V1K_Stueckliste.pdf#page=1):

- Sensor board `J1`: **2×6 male header, 1.27 mm pitch, SMD, Samtec SHF-106-01-L-D-SM**.
- Kit cable: **3M 3749/12 100**, 12 wires, 0.635 mm pitch flat cable, AWG30, **30 cm**, with two **Samtec FFSD-06-01-N** crimp sockets (2×6, 1.27 mm).
- The sensor board already carries **33 Ω series resistors R1–R4** on SDO, SDA (MOSI), SCL (SCK) and CS, and decoupling (C1 100 nF, C2 1 µF on VDD; C3 100 nF on VDDIO).
- Today's bench setup runs SPI at 5 MHz over this 30 cm cable through the MKIGIBV2.

### 4.2 Pinout of the carrier connector `J_SENS`

Use the same part as ST (**Samtec SHF-106-01-L-D-SM** or an equivalent shrouded, keyed 2×6 1.27 mm header) so the FFSD cable fits only one way. **Verify** keying orientation and pin 1 against the sensor board and the cable before the layout: with the ST cable, contact *n* at one end reaches contact *n* at the other ([wiring checklist](verdrahtung.md)).

| J_SENS | Signal | Carrier side |
| --- | --- | --- |
| 1 | VDD | `3V3_SENS` |
| 2 | GND | GND |
| 3 | VDDIO | `3V3_SENS` |
| 4 | SDO = MISO | `D9` |
| 5 | not connected on the sensor board | Optional: route to a pad / 0 Ω, do not drive (reserve for an own sensor head) |
| 6 | SDA = MOSI | `D10` through `R_MOSI` |
| 7 | not connected on the sensor board | As pin 5 |
| 8 | SCL = SCK | `D8` through `R_SCK` |
| 9 | not connected on the sensor board | As pin 5 |
| 10 | CS | `D3` through `R_CS` |
| 11 | INT1 | `JP_INT1` → `D1` |
| 12 | INT2 | `JP_INT2` → `D0` |

Pins 5, 7 and 9 are left unconnected by default. GND on the cable is only pin 2; therefore keep the cable short and do not count on it for shielding.

### 4.3 Signal conditioning on the carrier

- **Series resistors at the XIAO** in SCK, MOSI and CS: 0402/0603 footprint, start value **22 Ω** (the sensor board adds 33 Ω at its end). MISO already has 33 Ω at the sensor; put a 0 Ω footprint in MISO at the carrier for tuning. Final values from scope measurements on the prototype.
- **ESD protection** on all 7 signal lines and on `3V3_SENS` at `J_SENS`: a low-capacitance TVS array for 3.3 V logic (selection: **to do**, low capacitance so the 10 MHz SPI edges are not slowed).
- **Optional pull-down footprints** (not fitted) on INT1/INT2 at the jumper, so an open line cannot float if the jumper is closed and no sensor is attached.
- **Test points** on SCK, MOSI, MISO, CS, INT1, INT2, `3V3_SENS`, GND near `J_SENS`, spaced for a scope probe with ground spring.

### 4.4 Cable length

Rev A is designed for the **ST 30 cm cable**. Longer cables are not a design target. If later needed: lower the SPI clock (`spi clock` shell command) and measure, or move to an own sensor head with line drivers. Do not promise a length without a measurement on the prototype.

## 5. Power

- Source: XIAO `3V3` pad (its on-board regulator from USB VBUS). **Verify** the regulator part and its output current reserve in the [XIAO schematic](../referenz/pdf/Seeed_XIAO_ESP32S3_Schaltplan.pdf); Wi-Fi peaks of the ESP32-S3 come from the same regulator.
- Sensor branch `3V3_SENS`: ferrite bead (or 0 Ω option) from `3V3`, then 10 µF + 100 nF at `J_SENS`. The sensor board adds its own 1 µF and 2×100 nF.
- Qwiic branch `3V3_QWIIC`: separate 0 Ω / PTC footprint from `3V3`, 10 µF.
- **Optional footprint, not fitted:** a low-noise LDO from `VBUS` to `3V3_SENS` (SOT-23-5), selectable with 0 Ω jumpers against the ferrite path. Only if measurements show supply noise in the sensor data. If fitted, the sensor rail must still never see 5 V, and the LDO must not back-feed the XIAO's 3V3.
- Current budget: **to do** from datasheets: IIS3DWB in high-performance mode (**verify** in the [IIS3DWB datasheet](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf)), Qwiic reserve (suggest 100 mA max), XIAO itself.
- No battery. Keep the XIAO's battery pads on its underside free of copper and solder mask openings on the carrier, so nothing shorts them.

## 6. Other connectors

| Ref | Function | Proposal |
| --- | --- | --- |
| `J_QWIIC` | I2C sensors | JST SH 4-pin 1.0 mm, Qwiic/STEMMA QT order GND, 3V3, SDA, SCL. Pull-ups 4.7 kΩ to 3V3 on footprints, fitted |
| `J_DBG` | UART0 logs | 1×4 2.54 mm: GND, 3V3 (through 0 Ω, default open), TX (`D6`), RX (`D7`). Compatible with a 3.3 V USB-UART adapter |
| `J_EXT` | Expansion | 1×6 2.54 mm footprint: GND, 3V3, `D0`, `D2`, `D4`, `D5`, for prototypes. Not fitted by default |
| Reserve | CAN | **Not in Rev A**: no free pins. Record as a Rev B question (CAN would need a controller on SPI or the UART pins) |

## 7. Mechanical and layout

- Board as small as practical, 2 layers, 1.6 mm FR-4, solid ground on the bottom layer. Four mounting holes M2 or M3 (**decide**: enclosure not yet chosen).
- XIAO with USB-C **flush with the board edge**, cable accessible.
- **Antenna**: the XIAO ESP32S3 has a U.FL connector for an external antenna (**verify** for the exact variant in use). Keep the area under and around the XIAO's RF section free of copper and traces per Seeed's guidance, and leave room for the U.FL cable.
- `J_SENS` at the opposite edge from USB, so cable and USB do not cross. SPI traces short, over solid ground, series resistors next to the XIAO pads.
- Silkscreen: signal names at every connector, pin 1 marks, jumper default states, board name and revision, "3.3 V only on sensor connector".
- Assembly: hand-solderable (0603 preferred, 0402 only where required), all parts on the top side.

## 8. Verification plan for the prototype

1. Continuity and short check (3V3–GND, VBUS isolated from every sensor pin).
2. Power up with XIAO only, then with the sensor: firmware `status` shows `id 0x7B` (WHO_AM_I).
3. SPI at 1, 5 and 10 MHz: scope SCK/MOSI/MISO at both cable ends, choose series resistor values, then a 60 s full-rate recording with `scripts/capture_xyz.py` and `verify`: zero FIFO, SPI and tag errors.
4. Same with Wi-Fi active (TCP capture), to see supply and radio interaction.
5. Noise floor of a still sensor compared with the MKIGIBV2 setup (recordings in `docs/lokal/aufnahmen`).
6. Qwiic: one I2C sensor detected with an I2C scan.
7. INT1 jumper closed: confirm the firmware still runs clean (known fault mechanism, [diagnostics](../firmware/datenpfad-und-verarbeitung.md#why-int1-is-off)).

## 9. Work plan for the designer

1. **Collect and verify data** (cite document and page for each value):
   - XIAO ESP32S3: pad/GPIO map, footprint and pad pitch, height with sockets, regulator and its current, antenna variant and keep-out, underside pads. Sources: [XIAO schematic](../referenz/pdf/Seeed_XIAO_ESP32S3_Schaltplan.pdf) and Seeed's official footprint/KiCad library.
   - ESP32-S3 strapping pins: confirm GPIO1, 2, 3 usage is safe at boot (Espressif ESP32-S3 datasheet, strapping section).
   - IIS3DWB: supply range, current, SPI timing (max clock, setup/hold), pin capacitance. Source: [datasheet](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf), [AN5444](../referenz/pdf/ST_AN5444_IIS3DWB.pdf).
   - Samtec SHF-106-01-L-D-SM: footprint, keying, height; FFSD-06-01-N mating orientation.
   - Parts to select with datasheet evidence: ESD array, ferrite bead, optional LDO, Qwiic connector, socket strips.
2. **Schematic** in KiCad (8 or newer), with the net names of this document.
3. **Review** of the schematic against sections 2–5 (a circuit review with datasheet pages for every finding).
4. **Layout**, DRC, 3D check of the XIAO, cable and USB clearance.
5. **Outputs**: KiCad project, PDF schematic, BOM with manufacturer part numbers, Gerber/drill, pick-and-place, and an update of [wiring](verdrahtung.md) and the [pinout](xiao-esp32s3-pinout.md) pages for the carrier.

## 10. Open questions

| Question | Who | Effect |
| --- | --- | --- |
| Enclosure and mounting | User | Board outline, holes, connector positions |
| Exact XIAO variant (with/without camera board, antenna) | User | Footprint, antenna keep-out |
| Number of boards and assembly (hand or service) | User | Part sizes, BOM sourcing |
| Own sensor head later? | User | Whether pins 5/7/9 get a defined use now |
| CAN on the node | Project (CAN Edge integration) | Rev B; no pins left in Rev A |
