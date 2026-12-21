# V1 wiring and pinout review (area A)

**Date:** 2026-12-21 · **Scope:** V1 as committed (`hardware/v1/tools/gen.py` and the generated KiCad files), carrier and vibration daughterboard. Wiring, pin maps, footprints, cross-board connection, firmware pin compatibility, strapping and boot states, supplies and pull resistors, and a comparison with the ST reference board. SPICE and signal integrity are covered by separate reviews and are left out here. This review lists problems and open points. It does not release the design.

**Result in one line:** no blocking wiring error found. Every one of the 232 pads carries the net the schematic gives it. The DF40 contacts that the daughterboard uses meet the same net on the carrier at the same physical position. The IIS3DWB, TCA9536, TPS22919, MMBT3904, PESD24VS1UA and XIAO pin maps match their datasheets. The IIS3DWB signals reach GPIO4/7/8/9 as the firmware expects. Two firmware changes are needed before a second SPI device shares the bus (findings S1, S2). Several notes cover configuration options.

## 1. Method

1. **Source of truth.** [`gen.py`](../tools/gen.py) defines parts, footprints, pin order and nets (`design()`, lines 48–116). I read it in full and compared it with the [V1 README](../README.md), the [review checklist](../../../docs/todo/modular-sensor-pcb.md#review-checklist) and the [V1.1 rework plan](../../../docs/todo/modular-sensor-pcb-v1.1.md).
2. **Netlists and checks, read-only.** KiCad 8.0.9 `kicad-cli`. Outputs went to a scratch folder outside the repository; nothing in the repository was written except this file and the two scripts:
   - `sch export netlist --format kicadxml` for both boards
   - `sch erc --severity-all`: 0 violations on both boards
   - `pcb drc --schematic-parity --severity-all`: 0 violations, 0 unconnected pads and 0 parity problems on both boards
3. **Pad geometry.** [`wiring/dump_pads.py`](wiring/dump_pads.py) loads both `.kicad_pcb` files with the KiCad 8.0.9 `pcbnew` module and never saves them. It writes every pad with side, global position, size and net. [`wiring/wiring_check.py`](wiring/wiring_check.py) compares each pad net with the schematic netlist, builds the DF40 table by **physical position**, not by pad number, and checks that the mounting holes line up. Both boards use the same origin (100, 80) mm. Positions below are relative to it.
4. **Datasheets.** Local PDFs in [`docs/referenz/pdf/`](../../../docs/referenz/pdf/) and PartsPlan documents, cited by document and page. Decisive values were read on the page image, not only from extracted text.
5. **Firmware.** [`main/iis3dwb.cpp`](../../../main/iis3dwb.cpp) (pin constants lines 16–21, init lines 131–184) and `sdkconfig.defaults`.

Rerun:

```text
<KiCad 8.0.9>\bin\kicad-cli.exe sch export netlist --format kicadxml -o <out>\carrier.xml hardware\v1\carrier\carrier.kicad_sch   (same for vibration)
<KiCad 8.0.9>\bin\python.exe hardware\v1\verification\wiring\dump_pads.py <out>
python hardware\v1\verification\wiring\wiring_check.py <out>
```

`wiring_check.py` exits with 0 and reports "87 parts, 232 pads compared; mismatches: 0" on the committed files, and again after the carrier got the F2 outline (2026-12-21, working tree). The outline change moved no pad; only the routing changed.

## 2. Findings

Severity: **blocking** = the board would not work as intended · **should fix** = a function or a requirement is at risk under a stated condition · **note** = no failure shown, but worth recording. Each finding states whether V1.1 already plans the change.

### Blocking

None found with the evidence available.

### Should fix

**S1 · Firmware · IIS3DWB I²C interface stays enabled on the shared SPI bus.** *Confidence: conditional.*
- Observed: the firmware writes CTRL1_XL, CTRL3_C, CTRL6_C, the FIFO and INT1 registers, but never CTRL4_C (13h) ([`iis3dwb.cpp`, lines 158–170](../../../main/iis3dwb.cpp)). On the carrier, SCK, MOSI and MISO are shared by J1 (IIS3DWB), J2 (load card) and the Wio-SX1262 on the XIAO B2B connector ([README MCU pin map](../README.md#mcu-pin-map)).
- Datasheet: with CS high the IIS3DWB is in "SPI idle mode / I²C communication enabled" ([IIS3DWB DS12569 Rev 8, page 3, table 1, and page 4, table 2](../../../docs/referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=3)). SCL is the SPC pin (SCK) and SDA is the SDI pin (MOSI). `I2C_disable` (CTRL4_C bit 2) defaults to 0 ([page 34, tables 33 and 34](../../../docs/referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=34)).
- Applies when: the SX1262 or a J2 SPI device is addressed while the IIS3DWB CS is high. The IIS3DWB then listens to SCK/MOSI as an I²C bus. If the traffic forms a START condition and its address, it can acknowledge by pulling MOSI low and corrupt the other device's transfer. The bench never showed this because only one SPI device exists there.
- Fix: write CTRL4_C = 0x04 (I2C_disable = 1, all other bits 0 as required by footnote 1 of table 33) right after the WHO_AM_I check, before any other SPI device is used. This also turns off the internal CS pull-up (page 4, table 2); the board has external pull-ups R1 and R10, so CS stays high. The bit resets with the sensor, so the firmware must configure the IIS3DWB before it talks to other devices after every power-up.
- To confirm: logic analyser on SCK/MOSI/CS1 during SX1262 traffic with and without the bit.

**S2 · Firmware and Wio-SX1262 · chip select of the second SPI device during boot is not established.** *Confidence: not established.*
- Observed: SX1262 NSS is GPIO41 according to a firmware source quoted in the [Claude review, section 3](../../../docs/todo/modular-sensor-pcb-review.md#3-verified-facts) (Meshtastic `variant.h`, not a schematic). The carrier has no access to it. gen.py notes "Confirm NSS at reset" ([gen.py line 209](../tools/gen.py)).
- Datasheet: MTDI (GPIO41) has no pull-up or pull-down at reset ([ESP32-S3 datasheet v2.2, page 17, table 2-1](https://partsplanai.com/d/2d5a7cb7fd559d8d972bd88db32669c0196d23f22d7afaafb0f63d099b589a3f?page=17)).
- Applies when: the Wio-SX1262 board has no NSS pull-up. A floating NSS can select the SX1262 while the firmware reads the IIS3DWB, and both then drive MISO.
- Fix: in firmware, drive GPIO41 high before `spi_bus_initialize`, or confirm a pull-up on the Wio-SX1262 schematic. The [review, F4](../../../docs/todo/modular-sensor-pcb-review.md#f4-lora-kit-and-shared-spi-bus) already asks for pull-ups on both chip selects. The IIS3DWB side has them (R1, R10).
- To confirm: the Wio-SX1262 schematic, or a measurement of NSS during reset on the kit.

### Notes

**N1 · INT1 is not connected to the MCU by default.** The IIS3DWB INT1 reaches the carrier on J1 contact 11 (net `INT1`) and stops at TP12 and the open bridge R14 ([gen.py line 86](../tools/gen.py)). GPIO2 carries speed track B through the fitted R33 ([line 91](../tools/gen.py)). The firmware keeps INT1 off and reads the FIFO on a timer, and it configures GPIO2 only as a plain input ([`iis3dwb.cpp`, lines 167–180](../../../main/iis3dwb.cpp)), so this matches the firmware. An INT1 wake test from the [bring-up list](../../../docs/todo/modular-sensor-pcb.md#draft-release-and-hardware-verification) needs R14 closed **and R33 removed**.

**N2 · Shared `IRQ` net and the IIS3DWB power-up rule.** If R14 is closed while R33 stays fitted, R29 (10 kΩ to V3) pulls INT1 high through the off transistor Q2 while the sensor powers up. The datasheet requires INT1 to be low or open during power-up ([page 4, table 2](../../../docs/referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=4)). If R34 is closed, INT2 ("output forced to GND" by default, same table) holds `IRQ` low and speed track B stops working. The schematic note "close exactly one bridge" covers this ([gen.py line 196](../tools/gen.py)), but R33 is now a fitted resistor, not a bridge. State the rule as "fit exactly one of R33, R14, R15, R34" on the silkscreen and in the BOM. The planned V1.1 series resistors on the `IRQ` net ([part selection, section 4](../../../docs/todo/modular-sensor-pcb-v1.1-parts.md#4-review-corrections)) prevent driver contention but not the INT1 pull-up at power-up.

**N3 · MISO has no series resistor.** SCK, MOSI and CS have 22 Ω at the XIAO (R6, R7, R8). MISO goes directly from the J1 receptacle to D9. The ST sensor board puts 33 Ω in SDO, SDA/SDI, SCL and CS at its connector ([STEVAL-MKI208V1 schematic, page 1, R1–R4](../../../docs/referenz/pdf/ST_STEVAL-MKI208V1K_Schaltplaene.pdf#page=1)). Whether this matters at 5 MHz is a signal-integrity question for the SI review. A 0402/0603 footprint for a series resistor at the IIS3DWB SDO would cost little.

**N4 · RES pins 10 and 11 left open.** The daughterboard leaves IIS3DWB pins 10 and 11 unconnected. The datasheet allows this ("connect to VDD_IO or leave unconnected", internal pull-up, [page 3, footnote 3, and page 4](../../../docs/referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=3)). The ST sensor board ties both to GND ([STEVAL-MKI208V1 schematic, page 1](../../../docs/referenz/pdf/ST_STEVAL-MKI208V1K_Schaltplaene.pdf#page=1)), which the datasheet does not list as an option. Keep V1 as drawn. Pins 2 and 3 go to GND, which both sources allow.

**N5 · DF40 rating differs between datasheet editions.** The V1.1 plan quotes 30 V, −35 to +85 °C from the 2023 edition ([plan, D3](../../../docs/todo/modular-sensor-pcb-v1.1.md#decisions)). The 2026 edition (PartsPlan 6fc195e6…, [page 5](https://partsplanai.com/d/6fc195e61a343ba6c314f7c784e9eab8194818f87222903e8ff11493042c56e6?page=5)) states 0.3 A, 50 V AC/DC, −55 to +85 °C and 30 mating cycles. Both are far above the 3.3 V, milliampere signals on J1. Update the plan's citation if the edition matters for the rail temperature question.

**N6 · DF40 retention tabs and plug corner contacts are unconnected on both boards.** This follows Hirose: the plug's four corner contacts are retention tabs "not energized" ([page 14, note 3](https://partsplanai.com/d/6fc195e61a343ba6c314f7c784e9eab8194818f87222903e8ff11493042c56e6?page=14)).

**N7 · Speed inputs invert.** Q1 and Q2 pull `RPM_A` and `RPM_B` low when the sensor output is high. No speed firmware exists yet. It must count the falling edge on GPIO1 and GPIO2 as the sensor's rising edge, or the V1.1 non-inverting buffer replaces this ([part selection, section 1](../../../docs/todo/modular-sensor-pcb-v1.1-parts.md#1-speed-input-per-channel-d4)).

**N8 · Load-switch enables at power-up are safe.** TCA9536 P0 and P1 come up as inputs with a 100 kΩ (±20 %) internal pull-up ([TCA9536 datasheet, page 3, table 5-1, and page 15](https://partsplanai.com/d/96e8633ff5d8b9a43dcbf5062e0f9db3058027a4ce8bf8aa8442e304792afe87?page=15)). Against R1/R2 = 2.7 kΩ the `EN_M`/`EN_E` level is at most 3.6 V × 2.7/(80 + 2.7) = 0.12 V, below the TPS22919 ON-pin VIL of 0.35 V ([TPS22919 datasheet, page 4](https://partsplanai.com/d/743c59b01fb0891d2d0f1faba779161cd2d2b6c18edf68e6d5b3279016240c84?page=4)). `VMEAS` and the encoder supply stay off until the firmware writes the output register and then the configuration register (as gen.py notes, line 208). Unused P2 and P3 stay at the internal pull-up, so they do not float. U2's address 0x41 is fixed ([page 19, table 8-1](https://partsplanai.com/d/96e8633ff5d8b9a43dcbf5062e0f9db3058027a4ce8bf8aa8442e304792afe87?page=19)), as the schematic reserves.

**N9 · J4 debug UART is unprotected.** J4 TX/RX go straight to GPIO43/44 (TX through a 499 Ω resistor on the XIAO, [Seeed XIAO schematic, page 4, R6](../../../docs/referenz/pdf/Seeed_XIAO_ESP32S3_Schaltplan.pdf#page=4)). Use only 3.3 V adapters; label it. Pin 1 "TX" is the XIAO's output, so the adapter's RX goes there.

**N10 · Tracks and five tented vias under the XIAO.** The carrier runs F.Cu and B.Cu tracks and five vias (`SCL`, `SDA`, `TX` and two `GND`) between the XIAO pad rows. Before the F2 outline reroute of 2026-12-21 there were six (`SCL`, `SDA`, `TX`, `STRAP`, `GND`, `VBUS`). The board plots vias tented (`viasonmask no`). The XIAO ESP32S3 has exposed pads on its underside. Their positions were not checked against these vias (not in the local Seeed schematic). Confirm with the Seeed footprint drawing in package 4.

**N11 · Already planned in V1.1, confirmed here.** XIAO pads 1 (D0) and 14 (5 V) are shorter than the others and end inside the module edge (pad centres at y = 7.395 and 22.105 mm instead of 6.67 and 22.83 mm; [V1.1 R7](../../../docs/todo/modular-sensor-pcb-v1.1.md#1-starting-point)). GND tracks run under the IIS3DWB body (V1.1 R6). J2 shares SDA/SCL and SPI with an unpowered card (V1.1 R3, D5, and part selection section 4). D5/D6 conduct above about 24 V (V1.1 R2).

**N12 · BOM identity.** `MMBT3904` and `1N4148W` have no manufacturer in `bom.csv`. The B-E-C order was verified for onsemi MMBT3904L ([onsemi MMBT3904LT1/D Rev. 15, page 1](https://partsplanai.com/d/4b6e35033d04749744557f94dc6c5201952c1400d4e768c613c3441cd76ac592?page=1)); confirm it for the maker actually ordered. D3, D4 and D7 are "TVS TBD" and could not be checked.

**N13 · Schematic pin types (cosmetic).** The generator declares XIAO GND and the DF40 plug contacts 1 and 2 as `power_out` so that ERC passes ([gen.py lines 145 and 149](../tools/gen.py)). This does not affect the netlist. Altium's import will carry these types over.

## 3. DF40 J1 across the boards

**How the pair mates.** The receptacle DF40B-12DS-0.4V sits on the carrier top and the plug DF40C-12DP-0.4V on the daughterboard underside. Both footprints sit at (14.8, 14.8) mm, rotated 90°, and both boards share the origin and the mounting holes H1 (9.75, 4.75) and H2 (9.75, 24.75), which `wiring_check.py` confirms. Looking down on the stack, a plug pad at (x, y) therefore faces the receptacle pad at the same (x, y). Hirose states that neither half has polarity ([receptacle page 8, note 4; plug page 14, note 5](https://partsplanai.com/d/6fc195e61a343ba6c314f7c784e9eab8194818f87222903e8ff11493042c56e6?page=8)), so the pad positions alone set the contact mapping. The plug footprint is mirrored in y before it is flipped to the bottom ([gen.py lines 31–36](../tools/gen.py)). The table shows that this lands every plug pad n over receptacle pad n: same column (same y) and same row side (x < 14.8 or x > 14.8). The x offset between the rows (13.26 vs 13.445 mm) only reflects the different tail lengths of plug and receptacle.

**Footprint against Hirose.** Receptacle: 0.2 × 0.7 mm pads, rows 3.78 mm outside and 2.38 mm inside, 0.4 mm pitch, span B = 2.0 mm for 12 positions, retention tabs 1.2 mm beyond the last contact ([page 8](https://partsplanai.com/d/6fc195e61a343ba6c314f7c784e9eab8194818f87222903e8ff11493042c56e6?page=8)); the footprint has pads at ±1.54 mm, 0.2 × 0.7 mm, tabs at ±2.2 mm. Plug: 0.23 × 0.66 mm pads, rows 3.37 mm outside and 2.05 mm inside, corner contacts 0.35 mm wide with 0.3 mm gap to the last contact ([page 14](https://partsplanai.com/d/6fc195e61a343ba6c314f7c784e9eab8194818f87222903e8ff11493042c56e6?page=14)); the footprint has pads at ±1.355 mm, corner pads at ±1.475 mm. All match. The receptacle tab pad width (0.4 mm) is not dimensioned on page 8; it follows the KiCad 10 footprint (assumed, not verified).

| Contact | Carrier receptacle pad x, y (mm) | Carrier net | Facing plug pad x, y (mm) | Daughterboard net | IIS3DWB pin | Result |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 13.260, 15.800 | `V3` | 13.445, 15.800 | `V3` | 5, 8 via R2 (`VS`) | match |
| 2 | 16.340, 15.800 | `GND` | 16.155, 15.800 | `GND` | 2, 3, 6, 7 | match |
| 3 | 13.260, 15.400 | `MOSI` | 13.445, 15.400 | `MOSI` | 14 SDI | match |
| 4 | 16.340, 15.400 | `SDA` | 16.155, 15.400 | open | – | open on daughterboard |
| 5 | 13.260, 15.000 | `MISO` | 13.445, 15.000 | `MISO` | 1 SDO | match |
| 6 | 16.340, 15.000 | `SCL` | 16.155, 15.000 | open | – | open on daughterboard |
| 7 | 13.260, 14.600 | `SCK` | 13.445, 14.600 | `SCK` | 13 SPC | match |
| 8 | 16.340, 14.600 | `INT2` | 16.155, 14.600 | `INT2` | 9 INT2 | match |
| 9 | 13.260, 14.200 | `CS1` | 13.445, 14.200 | `CS1` | 12 CS | match |
| 10 | 16.340, 14.200 | `CS2_S` | 16.155, 14.200 | open | – | open on daughterboard |
| 11 | 13.260, 13.800 | `INT1` | 13.445, 13.800 | `INT1` | 4 INT1 | match |
| 12 | 16.340, 13.800 | `GND` | 16.155, 13.800 | `GND` | GND | match |
| 13–16 (tabs) | ±2.2 mm beyond the rows | open | ±1.475 mm | open | – | unconnected, as Hirose requires for the plug |

## 4. GPIO map against the firmware

XIAO pad to GPIO from the [Seeed XIAO schematic, page 4](../../../docs/referenz/pdf/Seeed_XIAO_ESP32S3_Schaltplan.pdf#page=4) (ESP32-S3R8 pins 6–14 and 49/50). Reset state from the [ESP32-S3 datasheet v2.2, page 16, table 2-1](https://partsplanai.com/d/2d5a7cb7fd559d8d972bd88db32669c0196d23f22d7afaafb0f63d099b589a3f?page=16) ("IE" = input enabled, no pull; blank = input disabled, no pull; WPU = weak pull-up).

| XIAO pad | GPIO | Reset state | Carrier net and path | Firmware (`iis3dwb.cpp`) | Status |
| --- | --- | --- | --- | --- | --- |
| D0 | 1 | IE | `RPM_A`: Q1 collector, R20 10 kΩ to V3, TP9 | not used | free for speed A (inverted, N7) |
| D1 | 2 | IE | `IRQ`: R33 0 Ω to `RPM_B` (Q2 collector, R29 10 kΩ to V3). Open: R14 `INT1`, R15 `DRDY`, R34 `INT2` | `PIN_INT1 = GPIO_NUM_2`, plain input, interrupt off | compatible; INT1 not connected by default (N1, N2) |
| D2 | 3 | IE, strapping | `STRAP`: R9 (DNP) to `CS2` (R11 10 kΩ to V3); XIAO B2B contact 3 | not used | floating at reset; see section 5 |
| D3 | 4 | no pull | `CS1_IO` – R8 22 Ω – `CS1` – J1.9 – IIS3DWB pin 12; R10 10 kΩ (carrier) and R1 10 kΩ (daughterboard) to 3.3 V | `PIN_CS = GPIO_NUM_4` | match |
| D4 | 5 | no pull | `SDA`: J1.4 (open on daughterboard), J2.3, U2 SDA, R12 4.7 kΩ to V3 | not used | U2 at 0x41 needs new firmware |
| D5 | 6 | no pull | `SCL`: J1.6, J2.4, U2 SCL, R13 4.7 kΩ to V3 | not used | as D4 |
| D6 | 43 (U0TXD) | WPU | `TX`: J4.1 | UART0 console | match |
| D7 | 44 (U0RXD) | WPU | `RX`: J4.2 | UART0 console | match |
| D8 | 7 | no pull | `SCK_IO` – R6 22 Ω – `SCK` – J1.7 – IIS3DWB pin 13; J2.9 | `PIN_SCK = GPIO_NUM_7` | match |
| D9 | 8 | no pull | `MISO` (no series resistor) – J1.5 – IIS3DWB pin 1; J2.11 | `PIN_MISO = GPIO_NUM_8` | match (N3) |
| D10 | 9 | no pull at reset, IE after | `MOSI_IO` – R7 22 Ω – `MOSI` – J1.3 – IIS3DWB pin 14; J2.10 | `PIN_MOSI = GPIO_NUM_9` | match |
| 3V3 | – | – | `V3`: all logic, J1.1, J2.1 (VLOG), U3 VIN | – | – |
| 5V | – | – | `VBUS` – R5 0 Ω – `V5` – R31 0 Ω – U4 VIN | – | – |

**Firmware changes needed for the carrier:** none for the IIS3DWB pins, SPI mode 0 or the clock. Before the radio or a J2 SPI card shares the bus: S1 (set `I2C_disable`) and S2 (drive SX1262 NSS high early). New code is needed for U2 (I²C on GPIO5/6, address 0x41, output register before configuration register) and for speed counting on GPIO1/GPIO2 with inverted polarity.

## 5. Strapping pins, boot states and pins the XIAO uses internally

- **GPIO0** (boot mode): weak pull-up at reset ([ESP32-S3 datasheet, page 32, table 3-1](https://partsplanai.com/d/2d5a7cb7fd559d8d972bd88db32669c0196d23f22d7afaafb0f63d099b589a3f?page=32)); on the XIAO it has R7 10 kΩ and the BOOT button and is not on a castellated pad. The carrier cannot reach it.
- **GPIO3** (JTAG signal source; only relevant if `EFUSE_STRAP_JTAG_SEL` is burned, same page): floating by default. On the carrier it reaches only R9 (DNP) and the XIAO B2B connector, so it floats at reset. If R9 is fitted, R11 pulls it high; with the default eFuse this changes nothing. Keep R9 open until the boot and radio checks, as the schematic says.
- **GPIO45, GPIO46**: not connected on the XIAO (ESP32-S3R8 pins 51 and 52 carry no-connect marks, Seeed schematic page 4) and not on castellated pads.
- **USB GPIO19/20**: used only by the XIAO's USB-C; not on castellated pads, untouched by the carrier.
- **XIAO internal use**: GPIO21 user LED, GPIO26–37 flash and octal PSRAM, GPIO10–18 and GPIO38–48 on the B2B connector (camera or Wio-SX1262). The B2B connector also carries D2 (GPIO3) and D8–D10 (SPI). Whether the Wio-SX1262 uses D2 is not established (only a firmware source; see S2).
- **Boot states of carrier-driven pins**: no GPIO on D0–D10 drives an output at reset (table 2-1). CS1 is held high by R1 ∥ R10 = 5 kΩ, CS2 by R11, so the IIS3DWB and a J2 device stay deselected and do not drive MISO. Q1 and Q2 pull `RPM_A`/`IRQ` only when a speed signal is present. U3/U4 stay off (N8). GPIO43 drives the ROM boot log on J4 TX, which is intended.

## 6. Supplies, pull resistors and maximum ratings

- **IIS3DWB supply.** VDD (pin 8) and VDDIO (pin 5) share `VS`, fed from `V3` through R2 = 4.7 Ω, with C1 = 100 nF at pin 5, C2 = 100 nF at pin 8 and C3 = 1 µF. The datasheet recommends 100 nF on each supply pin, placed as near as possible ([page 3, footnote 2; page 24, figure 20](../../../docs/referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=24)). Placement on the PCB: pin 5 to C1 about 1.6 mm of 0.24 mm track, pin 8 to C2 about 1.8 mm; both capacitor GND pads go to a GND via within 1 mm, the sensor GND pads to vias 0.9–1.5 mm away (GND tracks under the body, N11). VDD 2.1–3.6 V and VDDIO ≤ VDD + 0.1 V ([page 8, table 4](../../../docs/referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=8)) hold because both pins share one node. Drop across R2 at 1.3 mA maximum: 6 mV. Filtering behaviour is for the SPICE review.
- **Signal levels into the IIS3DWB.** All four SPI lines come from the 3.3 V XIAO. The limit is −0.3 V to VDDIO + 0.3 V ([page 9, table 6](../../../docs/referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=9)). `VS` trails `V3` by the R2·(C1+C2+C3) time constant of about 6 µs at power-up, while the ESP32-S3 outputs are still off; the only source is R10 (10 kΩ to V3 on CS), which limits any current to well under 1 mA.
- **Pull resistors.** CS1: R1 + R10, 5 kΩ total; with S1 applied the internal CS pull-up is off, and these keep CS defined. INT1: internal pull-down only, open on the carrier by default (meets the power-up rule). INT2: driven low by the sensor by default, open on the carrier. I²C: R12/R13 4.7 kΩ to V3, one pair for the whole bus (TCA9536 requires pull-ups, [page 16](https://partsplanai.com/d/96e8633ff5d8b9a43dcbf5062e0f9db3058027a4ce8bf8aa8442e304792afe87?page=16)). Speed outputs: R20/R29 10 kΩ to V3. TPS22919 ON: R1/R2 2.7 kΩ to GND, plus the device's own 530 kΩ smart pull-down ([TPS22919, page 5](https://partsplanai.com/d/743c59b01fb0891d2d0f1faba779161cd2d2b6c18edf68e6d5b3279016240c84?page=5)). QOD tied to VOUT, NC open, as the pin table allows ([page 3](https://partsplanai.com/d/743c59b01fb0891d2d0f1faba779161cd2d2b6c18edf68e6d5b3279016240c84?page=3)).

| Connector | Pins and nets | Highest level in normal use | Limit that applies |
| --- | --- | --- | --- |
| J1 DF40 | V3, GND, SPI, INT1/2, CS, I²C | 3.3 V, < 2 mA per contact | DF40 0.3 A, 50 V (2026 ed., N5); IIS3DWB −0.3 V to VDDIO + 0.3 V, VDD ≤ 4.8 V abs. max ([page 9](../../../docs/referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=9)) |
| J2 front end | VLOG = V3, VSW = VMEAS (switched V3), SDA, SCL, SPI, CS2, DRDY | 3.3 V | ESP32-S3 I/O at 3.3 V; table 5-1 of the ESP32-S3 datasheet gives no I/O-pin abs. max ([page 64](https://partsplanai.com/d/2d5a7cb7fd559d8d972bd88db32669c0196d23f22d7afaafb0f63d099b589a3f?page=64)), so the card must use VLOG levels (V1.1 D5) |
| J3 speed | J3_1 supply (R16 DNP), J3_2 GND, J3_3/J3_4 tracks (D5/D6), J3_5 AUX (R25 DNP) | ≤ 5 V sensor (V1 checklist) | PESD24VS1UA 24 V standoff (V1.1 R2); the track reaches only the MMBT3904 base through 20 kΩ / 10 kΩ, VEBO 6 V, VCEO 40 V ([onsemi, page 1](https://partsplanai.com/d/4b6e35033d04749744557f94dc6c5201952c1400d4e768c613c3441cd76ac592?page=1)); stage behaviour is for the SPICE review |
| J4 UART | TX, RX, GND | 3.3 V | direct GPIO43/44 (N9) |

## 7. Pin maps per part against the datasheets

| Ref | Part, package | Datasheet pin order | Footprint pad layout | Result |
| --- | --- | --- | --- | --- |
| U1 (vib.) | IIS3DWBTR, LGA-14 2.5 × 3.0 mm | 1 SDO, 2–3 RES, 4 INT1, 5 VDDIO, 6–7 GND, 8 VDD, 9 INT2, 10–11 RES, 12 CS, 13 SPC, 14 SDI; pins 1–4 on one short side, counter-clockwise in top view ([page 3, bottom view; page 24, top view](../../../docs/referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=24)) | pads 1–4 left (top to bottom), 5–7 bottom (left to right), 8–11 right (bottom to top), 12–14 top (right to left), 0.5 mm pitch; matches the top view | match |
| J1 (car.) | DF40B-12DS-0.4V | no polarity | section 3 | match |
| J1 (vib.) | DF40C-12DP-0.4V | no polarity | section 3 | match |
| U1 (car.) | Seeed XIAO ESP32S3 | 1 D0 … 7 D6, 8 D7 … 11 D10, 12 3V3, 13 GND, 14 5V, counter-clockwise from D0 at the USB end (Seeed schematic page 4, add-on connector) | pads 1–7 along the top from right to left, 8–14 along the bottom from left to right, USB end at +x (board edge) | match (pads 1 and 14 short, N11) |
| U2 | TCA9536DGKR, VSSOP-8 | 1 P0, 2 P1, 3 P2, 4 GND, 5 P3/INT, 6 SCL, 7 SDA, 8 VCC ([page 3](https://partsplanai.com/d/96e8633ff5d8b9a43dcbf5062e0f9db3058027a4ce8bf8aa8442e304792afe87?page=3)) | 1–4 left top to bottom, 5–8 right bottom to top, 0.65 mm | match |
| U3, U4 | TPS22919DCKR, SC-70-6 | 1 IN, 2 GND, 3 ON, 4 NC, 5 QOD, 6 VOUT ([page 3](https://partsplanai.com/d/743c59b01fb0891d2d0f1faba779161cd2d2b6c18edf68e6d5b3279016240c84?page=3)) | 1–3 left, 4–6 right bottom to top, 0.65 mm | match |
| Q1, Q2 | MMBT3904, SOT-23 | 1 B, 2 E, 3 C ([onsemi, page 1](https://partsplanai.com/d/4b6e35033d04749744557f94dc6c5201952c1400d4e768c613c3441cd76ac592?page=1)) | pads 1, 2 on one side, 3 opposite | match (maker not fixed, N12) |
| D5, D6 | PESD24VS1UA, SOD-323 | 1 K (cathode bar), 2 A ([Nexperia, page 2](https://partsplanai.com/d/05ce3dd07244d25673e8a64eaa49ab5252fb5014442d8b77a8be781d98bb7383?page=2)) | pad 1 = K on `J3_n`, pad 2 = A on GND | match; cathode on the signal as a unidirectional ESD clamp needs |
| D3, D4, D7 | TVS TBD, SOD-323, DNP | – | pad 1 = K on `J3_n` | not checkable |
| D2, D8 | 1N4148W, SOD-123, DNP | cathode band | pad 1 = K on `PULSE_x`, A on `PU_x` | assumed (pad 1 = cathode by KiCad convention), not verified on the page |
| J2, J3, J4 | generic 1.27 mm / 2.00 mm / 2.54 mm headers | placeholders | – | pin functions only; connectors not selected |

The full pad-by-pad table (both boards, 232 pads, with symbol pin name, schematic net, PCB pad net and position) is in the appendix.

## 8. Vibration board against the ST reference (STEVAL-MKI208V1)

From the [STEVAL-MKI208V1 schematic, page 1](../../../docs/referenz/pdf/ST_STEVAL-MKI208V1K_Schaltplaene.pdf#page=1) and the [BOM](../../../docs/referenz/pdf/ST_STEVAL-MKI208V1K_Stueckliste.pdf):

| Item | ST board | V1 daughterboard | Assessment |
| --- | --- | --- | --- |
| VDD decoupling | C1 100 nF + C2 1 µF on VDD | C2 100 nF at pin 8 + C3 1 µF | equivalent |
| VDDIO decoupling | C3 100 nF | C1 100 nF at pin 5 | equivalent |
| VDD and VDDIO | separate connector pins | one node `VS`, filtered by R2 4.7 Ω | allowed (VDDIO ≤ VDD + 0.1 V); filter is an addition |
| Series resistors | 33 Ω in SDO, SDA/SDI, SCL, CS at the connector | none on the daughterboard; 22 Ω on SCK, MOSI, CS at the XIAO; none on MISO | N3 |
| RES 2, 3 | GND | GND | same |
| RES 10, 11 | GND | open | N4, V1 follows the datasheet |
| CS pull-up | none | R1 10 kΩ (plus R10 on the carrier) | addition, needed with S1 |
| INT1, INT2 | to the connector | to the connector | same |
| Mounting | adhesive | two M2.5 screws and spacers | mechanical, outside this review |

Nothing on the ST board is missing from the V1 daughterboard except the series resistors (N3).

## 9. Not checked or not established

- **IIS3DWB land pattern against ST TN0018.** The pads are 0.625 × 0.32 mm for 0.475 × 0.25 mm leads, and their outer ends stop 0.025 mm inside the package outline. TN0018 is not in the repository, so the land pattern is not verified against ST's recommendation.
- **XIAO footprint dimensions** against Seeed's drawing, and the XIAO's underside pads against the vias under it (N10).
- **Wio-SX1262** schematic: NSS pull-up, use of D2/GPIO3, RF switch pins (S2).
- **PESD24VS1UA and SOD-323/SOD-123/SOT-23/SC-70/VSSOP land sizes** against the makers' recommended footprints (only pin order and pitch were checked).
- **1N4148W** pin 1 on the printed page; **TVS TBD** parts; the **J2/J3/J4 connectors**, which are placeholders.
- **The J3 encoder pin assignment**, which waits for the sensor datasheet.
- **Copper routing** beyond what is stated (decoupling paths, tracks under the XIAO). Placement, return paths and coupling belong to the SI review; the input stage and supply filter behaviour belong to the SPICE review.
- **Altium import** of pin types and nets.

## Appendix: pad-by-pad table

Generated by [`wiring/wiring_check.py`](wiring/wiring_check.py) from the committed boards. "Symbol pin" is the pin name in the project symbol; for the XIAO it is followed by the pad function and GPIO. Positions are relative to the board origin (100, 80) mm. Every row shows the same net in the schematic and on the PCB pad.
### carrier pin map

| Ref | Value | Footprint | Pad | Symbol pin | Schematic net | PCB pad net | Side, x, y (mm) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| C1 | 100n | C0603 | 1 | 1 | `V3` | `V3` | F, 26.945, 12.650 |
| C1 | 100n | C0603 | 2 | 2 | `GND` | `GND` | F, 28.495, 12.650 |
| C2 | 1u | C0603 | 1 | 1 | `V3` | `V3` | F, 22.775, 18.750 |
| C2 | 1u | C0603 | 2 | 2 | `GND` | `GND` | F, 24.325, 18.750 |
| C3 | 1u | C0603 | 1 | 1 | `SW_M` | `SW_M` | F, 25.975, 18.750 |
| C3 | 1u | C0603 | 2 | 2 | `GND` | `GND` | F, 27.525, 18.750 |
| C4 | 1u | C0603 | 1 | 1 | `VIN_E` | `VIN_E` | F, 18.125, 2.750 |
| C4 | 1u | C0603 | 2 | 2 | `GND` | `GND` | F, 19.675, 2.750 |
| C5 | 1u | C0603 | 1 | 1 | `SW_E` | `SW_E` | F, 21.325, 2.450 |
| C5 | 1u | C0603 | 2 | 2 | `GND` | `GND` | F, 22.875, 2.450 |
| C6 | 100p | C0603 | 1 | 1 | `BASE_A` | `BASE_A` | F, 23.375, 5.150 |
| C6 | 100p | C0603 | 2 | 2 | `GND` | `GND` | F, 24.925, 5.150 |
| C7 | 4u7 | C0603 | 1 | 1 | `V3` | `V3` | F, 44.575, 25.380 |
| C7 | 4u7 | C0603 | 2 | 2 | `GND` | `GND` | F, 46.125, 25.380 |
| C8 | 100p | C0603 | 1 | 1 | `BASE_B` | `BASE_B` | F, 26.675, 3.000 |
| C8 | 100p | C0603 | 2 | 2 | `GND` | `GND` | F, 28.225, 3.000 |
| D2 | 1N4148W | SOD123 | 1 | K | `PULSE_A` | `PULSE_A` | F, 13.150, 6.050 |
| D2 | 1N4148W | SOD123 | 2 | A | `PU_A` | `PU_A` | F, 16.450, 6.050 |
| D3 | 5V TVS TBD | SOD323 | 1 | K | `J3_1` | `J3_1` | F, 3.930, 10.750 |
| D3 | 5V TVS TBD | SOD323 | 2 | A | `GND` | `GND` | F, 6.030, 10.750 |
| D4 | TVS TBD | SOD323 | 1 | K | `J3_2` | `J3_2` | F, 3.930, 12.750 |
| D4 | TVS TBD | SOD323 | 2 | A | `GND` | `GND` | F, 6.030, 12.750 |
| D5 | PESD24VS1UA | SOD323 | 1 | K | `J3_3` | `J3_3` | F, 3.930, 14.750 |
| D5 | PESD24VS1UA | SOD323 | 2 | A | `GND` | `GND` | F, 6.030, 14.750 |
| D6 | PESD24VS1UA | SOD323 | 1 | K | `J3_4` | `J3_4` | F, 3.930, 16.750 |
| D6 | PESD24VS1UA | SOD323 | 2 | A | `GND` | `GND` | F, 6.030, 16.750 |
| D7 | TVS TBD | SOD323 | 1 | K | `J3_5` | `J3_5` | F, 3.930, 18.750 |
| D7 | TVS TBD | SOD323 | 2 | A | `GND` | `GND` | F, 6.030, 18.750 |
| D8 | 1N4148W | SOD123 | 1 | K | `PULSE_B` | `PULSE_B` | F, 13.150, 23.500 |
| D8 | 1N4148W | SOD123 | 2 | A | `PU_B` | `PU_B` | F, 16.450, 23.500 |
| J1 | SENSOR | DF40_Rcpt_12 | 1 | 3V3 | `V3` | `V3` | F, 13.260, 15.800 |
| J1 | SENSOR | DF40_Rcpt_12 | 2 | GND | `GND` | `GND` | F, 16.340, 15.800 |
| J1 | SENSOR | DF40_Rcpt_12 | 3 | SDI | `MOSI` | `MOSI` | F, 13.260, 15.400 |
| J1 | SENSOR | DF40_Rcpt_12 | 4 | SDA | `SDA` | `SDA` | F, 16.340, 15.400 |
| J1 | SENSOR | DF40_Rcpt_12 | 5 | SDO | `MISO` | `MISO` | F, 13.260, 15.000 |
| J1 | SENSOR | DF40_Rcpt_12 | 6 | SCL | `SCL` | `SCL` | F, 16.340, 15.000 |
| J1 | SENSOR | DF40_Rcpt_12 | 7 | SCK | `SCK` | `SCK` | F, 13.260, 14.600 |
| J1 | SENSOR | DF40_Rcpt_12 | 8 | INT2 | `INT2` | `INT2` | F, 16.340, 14.600 |
| J1 | SENSOR | DF40_Rcpt_12 | 9 | CS | `CS1` | `CS1` | F, 13.260, 14.200 |
| J1 | SENSOR | DF40_Rcpt_12 | 10 | CS2 | `CS2_S` | `CS2_S` | F, 16.340, 14.200 |
| J1 | SENSOR | DF40_Rcpt_12 | 11 | INT1 | `INT1` | `INT1` | F, 13.260, 13.800 |
| J1 | SENSOR | DF40_Rcpt_12 | 12 | GND | `GND` | `GND` | F, 16.340, 13.800 |
| J1 | SENSOR | DF40_Rcpt_12 | 13 | MP1 | `unconnected-(J1-MP1-Pad13)` | `unconnected-(J1-MP1-Pad13)` | F, 13.260, 17.000 |
| J1 | SENSOR | DF40_Rcpt_12 | 14 | MP2 | `unconnected-(J1-MP2-Pad14)` | `unconnected-(J1-MP2-Pad14)` | F, 16.340, 17.000 |
| J1 | SENSOR | DF40_Rcpt_12 | 15 | MP3 | `unconnected-(J1-MP3-Pad15)` | `unconnected-(J1-MP3-Pad15)` | F, 13.260, 12.600 |
| J1 | SENSOR | DF40_Rcpt_12 | 16 | MP4 | `unconnected-(J1-MP4-Pad16)` | `unconnected-(J1-MP4-Pad16)` | F, 16.340, 12.600 |
| J2 | FRONT END | Port_2x06 | 1 | VLOG | `V3` | `V3` | F, 19.365, 11.825 |
| J2 | FRONT END | Port_2x06 | 2 | GND | `GND` | `GND` | F, 20.635, 11.825 |
| J2 | FRONT END | Port_2x06 | 3 | SDA | `SDA` | `SDA` | F, 19.365, 13.095 |
| J2 | FRONT END | Port_2x06 | 4 | SCL | `SCL` | `SCL` | F, 20.635, 13.095 |
| J2 | FRONT END | Port_2x06 | 5 | DRDY | `DRDY` | `DRDY` | F, 19.365, 14.365 |
| J2 | FRONT END | Port_2x06 | 6 | CS2 | `CS2` | `CS2` | F, 20.635, 14.365 |
| J2 | FRONT END | Port_2x06 | 7 | GND | `GND` | `GND` | F, 19.365, 15.635 |
| J2 | FRONT END | Port_2x06 | 8 | GND | `GND` | `GND` | F, 20.635, 15.635 |
| J2 | FRONT END | Port_2x06 | 9 | SCK | `SCK` | `SCK` | F, 19.365, 16.905 |
| J2 | FRONT END | Port_2x06 | 10 | SDI | `MOSI` | `MOSI` | F, 20.635, 16.905 |
| J2 | FRONT END | Port_2x06 | 11 | SDO | `MISO` | `MISO` | F, 19.365, 18.175 |
| J2 | FRONT END | Port_2x06 | 12 | VSW | `VMEAS` | `VMEAS` | F, 20.635, 18.175 |
| J3 | SPEED | Speed_5 | 1 | P1 | `J3_1` | `J3_1` | F, 1.850, 10.750 |
| J3 | SPEED | Speed_5 | 2 | P2 | `J3_2` | `J3_2` | F, 1.850, 12.750 |
| J3 | SPEED | Speed_5 | 3 | P3 | `J3_3` | `J3_3` | F, 1.850, 14.750 |
| J3 | SPEED | Speed_5 | 4 | P4 | `J3_4` | `J3_4` | F, 1.850, 16.750 |
| J3 | SPEED | Speed_5 | 5 | P5 | `J3_5` | `J3_5` | F, 1.850, 18.750 |
| J4 | DEBUG | UART_3 | 1 | TX | `TX` | `TX` | F, 28.730, 27.000 |
| J4 | DEBUG | UART_3 | 2 | RX | `RX` | `RX` | F, 30.000, 27.000 |
| J4 | DEBUG | UART_3 | 3 | GND | `GND` | `GND` | F, 31.270, 27.000 |
| Q1 | MMBT3904 | SOT23 | 1 | B | `BASE_A` | `BASE_A` | F, 23.162, 10.300 |
| Q1 | MMBT3904 | SOT23 | 2 | E | `GND` | `GND` | F, 23.162, 12.200 |
| Q1 | MMBT3904 | SOT23 | 3 | C | `RPM_A` | `RPM_A` | F, 25.037, 11.250 |
| Q2 | MMBT3904 | SOT23 | 1 | B | `BASE_B` | `BASE_B` | F, 27.200, 6.787 |
| Q2 | MMBT3904 | SOT23 | 2 | E | `GND` | `GND` | F, 29.100, 6.787 |
| Q2 | MMBT3904 | SOT23 | 3 | C | `RPM_B` | `RPM_B` | F, 28.150, 4.912 |
| R1 | 2k7 1% | R0603 | 1 | 1 | `EN_M` | `EN_M` | F, 22.675, 23.250 |
| R1 | 2k7 1% | R0603 | 2 | 2 | `GND` | `GND` | F, 24.325, 23.250 |
| R10 | 10k | R0603 | 1 | 1 | `V3` | `V3` | F, 39.925, 3.950 |
| R10 | 10k | R0603 | 2 | 2 | `CS1` | `CS1` | F, 41.575, 3.950 |
| R11 | 10k | R0603 | 1 | 1 | `CS2` | `CS2` | F, 27.625, 25.050 |
| R11 | 10k | R0603 | 2 | 2 | `V3` | `V3` | F, 29.275, 25.050 |
| R12 | 4k7 | R0603 | 1 | 1 | `V3` | `V3` | F, 29.200, 19.375 |
| R12 | 4k7 | R0603 | 2 | 2 | `SDA` | `SDA` | F, 29.200, 17.725 |
| R13 | 4k7 | R0603 | 1 | 1 | `V3` | `V3` | F, 27.625, 20.850 |
| R13 | 4k7 | R0603 | 2 | 2 | `SCL` | `SCL` | F, 29.275, 20.850 |
| R14 | OPEN | Bridge | 1 | 1 | `INT1` | `INT1` | F, 36.910, 2.000 |
| R14 | OPEN | Bridge | 2 | 2 | `IRQ` | `IRQ` | F, 37.890, 2.000 |
| R15 | OPEN | Bridge | 1 | 1 | `DRDY` | `DRDY` | F, 40.010, 2.150 |
| R15 | OPEN | Bridge | 2 | 2 | `IRQ` | `IRQ` | F, 40.990, 2.150 |
| R16 | 0R DNP | R0603 | 1 | 1 | `J3_1` | `J3_1` | F, 7.525, 10.750 |
| R16 | 0R DNP | R0603 | 2 | 2 | `ENC_RAW` | `ENC_RAW` | F, 9.175, 10.750 |
| R17 | 10k | R0603 | 1 | 1 | `PULSE_A` | `PULSE_A` | F, 10.525, 12.750 |
| R17 | 10k | R0603 | 2 | 2 | `MID_A` | `MID_A` | F, 12.175, 12.750 |
| R18 | 10k | R0603 | 1 | 1 | `MID_A` | `MID_A` | F, 19.725, 9.800 |
| R18 | 10k | R0603 | 2 | 2 | `BASE_A` | `BASE_A` | F, 21.375, 9.800 |
| R19 | 10k | R0603 | 1 | 1 | `GND` | `GND` | F, 25.500, 8.425 |
| R19 | 10k | R0603 | 2 | 2 | `BASE_A` | `BASE_A` | F, 25.500, 6.775 |
| R2 | 2k7 1% | R0603 | 1 | 1 | `EN_E` | `EN_E` | F, 18.025, 7.250 |
| R2 | 2k7 1% | R0603 | 2 | 2 | `GND` | `GND` | F, 19.675, 7.250 |
| R20 | 10k | R0603 | 1 | 1 | `V3` | `V3` | F, 26.895, 11.050 |
| R20 | 10k | R0603 | 2 | 2 | `RPM_A` | `RPM_A` | F, 28.545, 11.050 |
| R21 | 4k7 DNP | R0603 | 1 | 1 | `ENC_RAW` | `ENC_RAW` | F, 13.425, 3.800 |
| R21 | 4k7 DNP | R0603 | 2 | 2 | `PU_A` | `PU_A` | F, 15.075, 3.800 |
| R22 | 0R | R0603 | 1 | 1 | `J3_2` | `J3_2` | F, 7.525, 12.750 |
| R22 | 0R | R0603 | 2 | 2 | `GND` | `GND` | F, 9.175, 12.750 |
| R23 | 0R | R0603 | 1 | 1 | `J3_3` | `J3_3` | F, 7.525, 14.750 |
| R23 | 0R | R0603 | 2 | 2 | `PULSE_A` | `PULSE_A` | F, 9.175, 14.750 |
| R24 | 0R | R0603 | 1 | 1 | `J3_4` | `J3_4` | F, 7.525, 16.750 |
| R24 | 0R | R0603 | 2 | 2 | `PULSE_B` | `PULSE_B` | F, 9.175, 16.750 |
| R25 | 0R DNP | R0603 | 1 | 1 | `J3_5` | `J3_5` | F, 7.525, 18.750 |
| R25 | 0R DNP | R0603 | 2 | 2 | `AUX` | `AUX` | F, 9.175, 18.750 |
| R26 | 10k | R0603 | 1 | 1 | `PULSE_B` | `PULSE_B` | F, 10.525, 16.750 |
| R26 | 10k | R0603 | 2 | 2 | `MID_B` | `MID_B` | F, 12.175, 16.750 |
| R27 | 10k | R0603 | 1 | 1 | `MID_B` | `MID_B` | F, 27.025, 8.700 |
| R27 | 10k | R0603 | 2 | 2 | `BASE_B` | `BASE_B` | F, 28.675, 8.700 |
| R28 | 10k | R0603 | 1 | 1 | `GND` | `GND` | F, 25.175, 1.400 |
| R28 | 10k | R0603 | 2 | 2 | `BASE_B` | `BASE_B` | F, 26.825, 1.400 |
| R29 | 10k | R0603 | 1 | 1 | `V3` | `V3` | F, 29.725, 2.250 |
| R29 | 10k | R0603 | 2 | 2 | `RPM_B` | `RPM_B` | F, 31.375, 2.250 |
| R3 | 0R | R0805 | 1 | 1 | `SW_M` | `SW_M` | F, 25.825, 23.250 |
| R3 | 0R | R0805 | 2 | 2 | `VMEAS` | `VMEAS` | F, 27.875, 23.250 |
| R30 | 4k7 DNP | R0603 | 1 | 1 | `ENC_RAW` | `ENC_RAW` | F, 13.425, 25.800 |
| R30 | 4k7 DNP | R0603 | 2 | 2 | `PU_B` | `PU_B` | F, 15.075, 25.800 |
| R31 | 0R | R0603 | 1 | 1 | `V5` | `V5` | F, 13.875, 8.150 |
| R31 | 0R | R0603 | 2 | 2 | `VIN_E` | `VIN_E` | F, 15.525, 8.150 |
| R32 | 0R DNP | R0603 | 1 | 1 | `V3` | `V3` | F, 10.675, 8.150 |
| R32 | 0R DNP | R0603 | 2 | 2 | `VIN_E` | `VIN_E` | F, 12.325, 8.150 |
| R33 | 0R | R0603 | 1 | 1 | `RPM_B` | `RPM_B` | F, 33.275, 2.000 |
| R33 | 0R | R0603 | 2 | 2 | `IRQ` | `IRQ` | F, 34.925, 2.000 |
| R34 | OPEN | Bridge | 1 | 1 | `INT2` | `INT2` | F, 33.610, 3.850 |
| R34 | OPEN | Bridge | 2 | 2 | `IRQ` | `IRQ` | F, 34.590, 3.850 |
| R35 | OPEN | Bridge | 1 | 1 | `CS2_S` | `CS2_S` | F, 10.810, 20.600 |
| R35 | OPEN | Bridge | 2 | 2 | `CS2` | `CS2` | F, 11.790, 20.600 |
| R4 | 0R | R0805 | 1 | 1 | `SW_E` | `SW_E` | F, 21.175, 8.000 |
| R4 | 0R | R0805 | 2 | 2 | `ENC_RAW` | `ENC_RAW` | F, 23.225, 8.000 |
| R5 | 0R | R0805 | 1 | 1 | `VBUS` | `VBUS` | F, 35.475, 27.550 |
| R5 | 0R | R0805 | 2 | 2 | `V5` | `V5` | F, 37.525, 27.550 |
| R6 | 22R | R0603 | 1 | 1 | `SCK` | `SCK` | F, 38.075, 25.450 |
| R6 | 22R | R0603 | 2 | 2 | `SCK_IO` | `SCK_IO` | F, 39.725, 25.450 |
| R7 | 22R | R0603 | 1 | 1 | `MOSI` | `MOSI` | F, 41.475, 25.450 |
| R7 | 22R | R0603 | 2 | 2 | `MOSI_IO` | `MOSI_IO` | F, 43.125, 25.450 |
| R8 | 22R | R0603 | 1 | 1 | `CS1` | `CS1` | F, 43.075, 3.950 |
| R8 | 22R | R0603 | 2 | 2 | `CS1_IO` | `CS1_IO` | F, 44.725, 3.950 |
| R9 | 22R DNP | R0603 | 1 | 1 | `CS2` | `CS2` | F, 44.325, 1.800 |
| R9 | 22R DNP | R0603 | 2 | 2 | `STRAP` | `STRAP` | F, 45.975, 1.800 |
| TP1 | SCK | Probe | 1 | 1 | `SCK` | `SCK` | F, 35.000, 25.300 |
| TP10 | V3 | Probe | 1 | 1 | `V3` | `V3` | F, 44.300, 27.750 |
| TP11 | VBUS | Probe | 1 | 1 | `VBUS` | `VBUS` | F, 38.950, 27.650 |
| TP12 | INT1 | Probe | 1 | 1 | `INT1` | `INT1` | F, 18.900, 21.000 |
| TP13 | AUX | Probe | 1 | 1 | `AUX` | `AUX` | F, 11.300, 18.750 |
| TP14 | RPM_B | Probe | 1 | 1 | `RPM_B` | `RPM_B` | F, 28.300, 1.450 |
| TP2 | MISO | Probe | 1 | 1 | `MISO` | `MISO` | F, 36.650, 25.300 |
| TP3 | MOSI | Probe | 1 | 1 | `MOSI` | `MOSI` | F, 40.400, 27.700 |
| TP4 | CS1 | Probe | 1 | 1 | `CS1` | `CS1` | F, 42.700, 1.650 |
| TP5 | SDA | Probe | 1 | 1 | `SDA` | `SDA` | F, 33.000, 25.300 |
| TP6 | SCL | Probe | 1 | 1 | `SCL` | `SCL` | F, 26.200, 25.000 |
| TP7 | GND | Probe | 1 | 1 | `GND` | `GND` | F, 33.800, 27.250 |
| TP8 | VMEAS | Probe | 1 | 1 | `VMEAS` | `VMEAS` | F, 24.750, 25.000 |
| TP9 | RPM_A | Probe | 1 | 1 | `RPM_A` | `RPM_A` | F, 22.850, 20.300 |
| U1 | XIAO ESP32S3 | XIAO | 1 | D0_IO1 = D0 / GPIO1 | `RPM_A` | `RPM_A` | F, 48.320, 7.395 |
| U1 | XIAO ESP32S3 | XIAO | 2 | D1_IO2 = D1 / GPIO2 | `IRQ` | `IRQ` | F, 45.780, 6.760 |
| U1 | XIAO ESP32S3 | XIAO | 3 | D2_IO3 = D2 / GPIO3 | `STRAP` | `STRAP` | F, 43.240, 6.670 |
| U1 | XIAO ESP32S3 | XIAO | 4 | D3_IO4 = D3 / GPIO4 | `CS1_IO` | `CS1_IO` | F, 40.700, 6.670 |
| U1 | XIAO ESP32S3 | XIAO | 5 | D4_IO5 = D4 / GPIO5 | `SDA` | `SDA` | F, 38.160, 6.670 |
| U1 | XIAO ESP32S3 | XIAO | 6 | D5_IO6 = D5 / GPIO6 | `SCL` | `SCL` | F, 35.620, 6.670 |
| U1 | XIAO ESP32S3 | XIAO | 7 | D6_TX = D6 / GPIO43 (U0TXD) | `TX` | `TX` | F, 33.080, 6.670 |
| U1 | XIAO ESP32S3 | XIAO | 8 | D7_RX = D7 / GPIO44 (U0RXD) | `RX` | `RX` | F, 33.080, 22.830 |
| U1 | XIAO ESP32S3 | XIAO | 9 | D8_IO7 = D8 / GPIO7 | `SCK_IO` | `SCK_IO` | F, 35.620, 22.830 |
| U1 | XIAO ESP32S3 | XIAO | 10 | D9_IO8 = D9 / GPIO8 | `MISO` | `MISO` | F, 38.160, 22.830 |
| U1 | XIAO ESP32S3 | XIAO | 11 | D10_IO9 = D10 / GPIO9 | `MOSI_IO` | `MOSI_IO` | F, 40.700, 22.830 |
| U1 | XIAO ESP32S3 | XIAO | 12 | 3V3 = 3V3 | `V3` | `V3` | F, 43.240, 22.830 |
| U1 | XIAO ESP32S3 | XIAO | 13 | GND = GND | `GND` | `GND` | F, 45.780, 22.740 |
| U1 | XIAO ESP32S3 | XIAO | 14 | 5V = 5V | `VBUS` | `VBUS` | F, 48.320, 22.105 |
| U2 | TCA9536DGKR | VSSOP8 | 1 | P0 | `EN_M` | `EN_M` | F, 24.037, 14.225 |
| U2 | TCA9536DGKR | VSSOP8 | 2 | P1 | `EN_E` | `EN_E` | F, 24.037, 14.875 |
| U2 | TCA9536DGKR | VSSOP8 | 3 | P2 | `unconnected-(U2-P2-Pad3)` | `unconnected-(U2-P2-Pad3)` | F, 24.037, 15.525 |
| U2 | TCA9536DGKR | VSSOP8 | 4 | GND | `GND` | `GND` | F, 24.037, 16.175 |
| U2 | TCA9536DGKR | VSSOP8 | 5 | P3 | `unconnected-(U2-P3-Pad5)` | `unconnected-(U2-P3-Pad5)` | F, 28.262, 16.175 |
| U2 | TCA9536DGKR | VSSOP8 | 6 | SCL | `SCL` | `SCL` | F, 28.262, 15.525 |
| U2 | TCA9536DGKR | VSSOP8 | 7 | SDA | `SDA` | `SDA` | F, 28.262, 14.875 |
| U2 | TCA9536DGKR | VSSOP8 | 8 | VCC | `V3` | `V3` | F, 28.262, 14.225 |
| U3 | TPS22919DCKR | SC70_6 | 1 | VIN | `V3` | `V3` | F, 24.200, 20.350 |
| U3 | TPS22919DCKR | SC70_6 | 2 | GND | `GND` | `GND` | F, 24.200, 21.000 |
| U3 | TPS22919DCKR | SC70_6 | 3 | ON | `EN_M` | `EN_M` | F, 24.200, 21.650 |
| U3 | TPS22919DCKR | SC70_6 | 4 | NC | `unconnected-(U3-NC-Pad4)` | `unconnected-(U3-NC-Pad4)` | F, 26.100, 21.650 |
| U3 | TPS22919DCKR | SC70_6 | 5 | QOD | `SW_M` | `SW_M` | F, 26.100, 21.000 |
| U3 | TPS22919DCKR | SC70_6 | 6 | VOUT | `SW_M` | `SW_M` | F, 26.100, 20.350 |
| U4 | TPS22919DCKR | SC70_6 | 1 | VIN | `VIN_E` | `VIN_E` | F, 19.550, 4.350 |
| U4 | TPS22919DCKR | SC70_6 | 2 | GND | `GND` | `GND` | F, 19.550, 5.000 |
| U4 | TPS22919DCKR | SC70_6 | 3 | ON | `EN_E` | `EN_E` | F, 19.550, 5.650 |
| U4 | TPS22919DCKR | SC70_6 | 4 | NC | `unconnected-(U4-NC-Pad4)` | `unconnected-(U4-NC-Pad4)` | F, 21.450, 5.650 |
| U4 | TPS22919DCKR | SC70_6 | 5 | QOD | `SW_E` | `SW_E` | F, 21.450, 5.000 |
| U4 | TPS22919DCKR | SC70_6 | 6 | VOUT | `SW_E` | `SW_E` | F, 21.450, 4.350 |

### vibration pin map

| Ref | Value | Footprint | Pad | Symbol pin | Schematic net | PCB pad net | Side, x, y (mm) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| C1 | 100n | C0603 | 1 | 1 | `VS` | `VS` | F, 9.475, 12.950 |
| C1 | 100n | C0603 | 2 | 2 | `GND` | `GND` | F, 11.025, 12.950 |
| C2 | 100n | C0603 | 1 | 1 | `VS` | `VS` | F, 13.150, 11.025 |
| C2 | 100n | C0603 | 2 | 2 | `GND` | `GND` | F, 13.150, 9.475 |
| C3 | 1u | C0603 | 1 | 1 | `VS` | `VS` | F, 9.425, 15.000 |
| C3 | 1u | C0603 | 2 | 2 | `GND` | `GND` | F, 10.975, 15.000 |
| J1 | SENSOR | DF40_Plug_12 | 1 | 3V3 | `V3` | `V3` | B, 13.445, 15.800 |
| J1 | SENSOR | DF40_Plug_12 | 2 | GND | `GND` | `GND` | B, 16.155, 15.800 |
| J1 | SENSOR | DF40_Plug_12 | 3 | SDI | `MOSI` | `MOSI` | B, 13.445, 15.400 |
| J1 | SENSOR | DF40_Plug_12 | 4 | SDA | `unconnected-(J1-SDA-Pad4)` | `unconnected-(J1-SDA-Pad4)` | B, 16.155, 15.400 |
| J1 | SENSOR | DF40_Plug_12 | 5 | SDO | `MISO` | `MISO` | B, 13.445, 15.000 |
| J1 | SENSOR | DF40_Plug_12 | 6 | SCL | `unconnected-(J1-SCL-Pad6)` | `unconnected-(J1-SCL-Pad6)` | B, 16.155, 15.000 |
| J1 | SENSOR | DF40_Plug_12 | 7 | SCK | `SCK` | `SCK` | B, 13.445, 14.600 |
| J1 | SENSOR | DF40_Plug_12 | 8 | INT2 | `INT2` | `INT2` | B, 16.155, 14.600 |
| J1 | SENSOR | DF40_Plug_12 | 9 | CS | `CS1` | `CS1` | B, 13.445, 14.200 |
| J1 | SENSOR | DF40_Plug_12 | 10 | CS2 | `unconnected-(J1-CS2-Pad10)` | `unconnected-(J1-CS2-Pad10)` | B, 16.155, 14.200 |
| J1 | SENSOR | DF40_Plug_12 | 11 | INT1 | `INT1` | `INT1` | B, 13.445, 13.800 |
| J1 | SENSOR | DF40_Plug_12 | 12 | GND | `GND` | `GND` | B, 16.155, 13.800 |
| J1 | SENSOR | DF40_Plug_12 | 13 | MP1 | `unconnected-(J1-MP1-Pad13)` | `unconnected-(J1-MP1-Pad13)` | B, 13.445, 16.275 |
| J1 | SENSOR | DF40_Plug_12 | 14 | MP2 | `unconnected-(J1-MP2-Pad14)` | `unconnected-(J1-MP2-Pad14)` | B, 16.155, 16.275 |
| J1 | SENSOR | DF40_Plug_12 | 15 | MP3 | `unconnected-(J1-MP3-Pad15)` | `unconnected-(J1-MP3-Pad15)` | B, 13.445, 13.325 |
| J1 | SENSOR | DF40_Plug_12 | 16 | MP4 | `unconnected-(J1-MP4-Pad16)` | `unconnected-(J1-MP4-Pad16)` | B, 16.155, 13.325 |
| R1 | 10k | R0603 | 1 | 1 | `CS1` | `CS1` | F, 12.675, 7.550 |
| R1 | 10k | R0603 | 2 | 2 | `VS` | `VS` | F, 14.325, 7.550 |
| R2 | 4R7 | R0603 | 1 | 1 | `VS` | `VS` | F, 13.675, 19.250 |
| R2 | 4R7 | R0603 | 2 | 2 | `V3` | `V3` | F, 15.325, 19.250 |
| TP1 | GND | Probe | 1 | 1 | `GND` | `GND` | F, 11.000, 18.000 |
| TP2 | VS | Probe | 1 | 1 | `VS` | `VS` | F, 9.000, 18.000 |
| U1 | IIS3DWBTR | LGA14 | 1 | SDO | `MISO` | `MISO` | F, 9.237, 9.750 |
| U1 | IIS3DWBTR | LGA14 | 2 | RES | `GND` | `GND` | F, 9.237, 10.250 |
| U1 | IIS3DWBTR | LGA14 | 3 | RES | `GND` | `GND` | F, 9.237, 10.750 |
| U1 | IIS3DWBTR | LGA14 | 4 | INT1 | `INT1` | `INT1` | F, 9.237, 11.250 |
| U1 | IIS3DWBTR | LGA14 | 5 | VDDIO | `VS` | `VS` | F, 9.900, 11.412 |
| U1 | IIS3DWBTR | LGA14 | 6 | GND | `GND` | `GND` | F, 10.400, 11.412 |
| U1 | IIS3DWBTR | LGA14 | 7 | GND | `GND` | `GND` | F, 10.900, 11.412 |
| U1 | IIS3DWBTR | LGA14 | 8 | VDD | `VS` | `VS` | F, 11.562, 11.250 |
| U1 | IIS3DWBTR | LGA14 | 9 | INT2 | `INT2` | `INT2` | F, 11.562, 10.750 |
| U1 | IIS3DWBTR | LGA14 | 10 | RES | `unconnected-(U1-RES-Pad10)` | `unconnected-(U1-RES-Pad10)` | F, 11.562, 10.250 |
| U1 | IIS3DWBTR | LGA14 | 11 | RES | `unconnected-(U1-RES-Pad11)` | `unconnected-(U1-RES-Pad11)` | F, 11.562, 9.750 |
| U1 | IIS3DWBTR | LGA14 | 12 | CS | `CS1` | `CS1` | F, 10.900, 9.588 |
| U1 | IIS3DWBTR | LGA14 | 13 | SPC | `SCK` | `SCK` | F, 10.400, 9.588 |
| U1 | IIS3DWBTR | LGA14 | 14 | SDI | `MOSI` | `MOSI` | F, 9.900, 9.588 |


