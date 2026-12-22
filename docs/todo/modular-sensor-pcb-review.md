# Modular sensor PCB: plan review

[Plan under review](modular-sensor-pcb.md) · [Earlier Rev A requirements](../hardware/traegerplatine-anforderungen.md) · [Interval mode and operating modes](../firmware/intervallbetrieb-und-betriebsarten.md) · [XIAO schematic](../referenz/pdf/Seeed_XIAO_ESP32S3_Schaltplan.pdf) · [Current wiring](../hardware/verdrahtung.md)

This page records the independent review of the plan for the first board, V1, on 2026-12-18. It explains why the speed input, the pin budget and the grounding look the way they do.

> [!NOTE] Review record, not the current design
> [Carrier Rev A](../../hardware/v1/README.md) replaced V1 on 2026-12-22. The table shows what became of the findings.

| Finding | Outcome in Rev A |
| --- | --- |
| [F1](#f1-the-speed-input-is-missing) Speed input missing | Two inputs with Schmitt triggers. The [encoder is still unknown](../../hardware/v1/verification/README.md#which-encoder-fits-the-speed-input) |
| [F2](#f2-mechanical-coupling-of-the-sensor) Sensor on a bending board | Solved differently: the sensor moves out of the case onto the machine |
| [F3](#f3-pin-budget) No free pin | Three pads on the underside of the XIAO are used in addition (GPIO39 to 41) |
| [F4](#f4-lora-kit-and-shared-spi-bus) LoRa on the shared bus | No LoRa module. The SD NAND shares the bus instead, both chip selects have pull-ups |
| [F5](#f5-measurement-input-and-front-ends) Front end for torque and load | Strain-gauge bridge with an ADS1234 as the DMS build. It replaces the vibration sensor, both at once are not possible |
| [F6](#f6-grounding-and-emc-of-the-external-harness) EMC of external cables | TVS diodes at the speed inputs and at the SPI contacts. Shielding and ground loops are open |
| [F7](#f7-sensor-supply) Sensor supply | Own load switch with capacitors, no filter or separate regulator on the carrier |
| [F8](#f8-spi-and-test-access) Resistors and test points | Series resistors are there. Test points only for the supplies |
| [F9](#f9-keep-firmware-and-documents-aligned) One board definition in the firmware | Open |
| [F10](#f10-later-battery-variant-not-v1) Battery variant | Battery input with converter behind the open link R1. No charger, no fuel gauge |

The review concluded that V1 can start with the working assumptions in [section 2](#2-working-assumptions-for-v1). The torque and load front end stays generic until the sensors are known. The agreed outcome is in the plan's [V1 draft decisions](modular-sensor-pcb.md#v1-draft-decisions-after-the-review) and [review checklist](modular-sensor-pcb.md#review-checklist); later decisions are in the [V1.1 rework plan](modular-sensor-pcb-v1.1.md). 

## 1. Context from 2026-12-18

- **Application.** The node measures in intervals (10 min to 1 h), evaluates on the ESP32-S3, sends and sleeps. A speed, load and torque input lets the node diagnose bearing faults itself. Continuous measurement stays available for bench setups and training runs. [Concept](../firmware/intervallbetrieb-und-betriebsarten.md)
- **V1 has no battery.** The battery and solar build gets another enclosure. V1 is powered from the XIAO's USB-C only. Keep the pin map usable for the later battery variant.
- **Target build (answers of 2026-12-18).** The node sits on the stationary bearing housing of a machine shaft, with a battery of about 7 Ah. Vibration, speed and load run on the same node at the same time. The speed sensor sits elsewhere and connects by cable through a **5-pin connector**. The sensor itself is not available yet, so its pinout, levels and number of channels are unknown.
- **Division of work.** The ESP computes features and diagnosis. CAN Edge stores, displays, alarms and keeps long-term trends.
- **LoRa.** According to the project, the LoRa link is not limited by a duty cycle. The basis for this is still to be documented.

## 2. Working assumptions for V1

| Topic | Assumption |
| --- | --- |
| Supply | XIAO USB-C only, 5 V `VBUS` and the XIAO's 3.3 V. No battery, no charger, no fuel gauge |
| Switched rails | Load switch for the measurement input's 3.3 V, controlled by firmware. Optional switched encoder supply (3.3 V or 5 V from `VBUS`) on the external connector only, never on sensor supply or IIS3DWB signal pins |
| Current measurement | Jumper or shunt footprint in the `VBUS` input and in the switched rail, for the energy model of interval mode |
| Vibration sensor | Bare IIS3DWB on a rigidly fixed sensor board. CS on D3, SPI on D8/D9/D10 as today. INT1 to D1 through a solder jumper |
| Speed input | A 5-pin connector for the speed sensor. Two protected pulse inputs for 5–24 V signals (open collector or push-pull): channel A to D0/GPIO1, channel B to D1/GPIO2 through a solder jumper. Many speed sensors with five pins carry supply, ground, two channels and shield, but this one is not known yet, so route every connector pin through a population option. Switched sensor supply on the connector |
| Torque and load | Generic measurement input, see [F5](#f5-measurement-input-and-front-ends). The front end is a plug-in assembly added once the sensor is known |
| LoRa | Seeed XIAO ESP32S3 and Wio-SX1262 kit on the XIAO's board-to-board connector |
| Debug | UART0 on D6/D7 to a debug header, as today |

Pin map for V1:

| XIAO pad | GPIO | Use |
| --- | --- | --- |
| D0 | 1 | Speed channel A (MCPWM capture, RTC GPIO) |
| D1 | 2 | Speed channel B, IIS3DWB INT1 for wake on vibration, or a front-end DRDY, selected by solder jumper. Interval mode wakes by timer, so channel B has priority |
| D2 | 3 | CS2 of a front-end ADC on the shared SPI bus. **Verify** the strapping behaviour of GPIO3 and that the Wio-SX1262 board does not use D2, which is also on the B2B connector |
| D3 | 4 | IIS3DWB CS |
| D4 / D5 | 5 / 6 | I²C to the measurement input: ID EEPROM per assembly, I²C ADC or I/O expander for enables |
| D6 / D7 | 43 / 44 | UART0 debug |
| D8 / D9 / D10 | 7 / 8 / 9 | Shared SPI: IIS3DWB, SX1262, front-end ADC |
| B2B | 38–42 | SX1262 through the kit: RXEN 38, DIO1 39, BUSY 40, CS 41, RESET 42 |

No castellated pad is left. Slow functions therefore go on I²C.

## 3. Verified facts

| Fact | Source |
| --- | --- |
| The XIAO's B2B connector `J3` is a Hirose DF40C-30DP-0.4V. It carries D2, D8–D10, IO10–IO18, IO21, IO38–IO42, IO47, IO48, `VIN` and 3.3 V | [XIAO schematic](../referenz/pdf/Seeed_XIAO_ESP32S3_Schaltplan.pdf#page=4) |
| The 3.3 V rail comes from an SGM6029 DC-DC converter rated 600 mA | same, page 3 and 4 |
| The battery charger SGM40567 charges at 110 mA and has no temperature input. The XIAO has no battery voltage divider and no 32 kHz crystal | same, page 4. Relevant for the battery variant |
| The kit uses SCK 7, MISO 8, MOSI 9, CS 41, RESET 42, BUSY 40, DIO1 39, RXEN 38. DIO2 switches the antenna, DIO3 powers the TCXO at 1.8 V | [Meshtastic `variant.h`](https://github.com/meshtastic/firmware/blob/develop/variants/esp32s3/seeed_xiao_s3/variant.h), firmware source, not a schematic |
| The Wio-SX1262 connects through the B2B interface and is sold only within the kit | [Seeed wiki](https://wiki.seeedstudio.com/get_started_with_esp32s3_meshcore/#connected-to-sx-1262) |
| The IIS3DWB driver adds its own SPI device and uses polling and queued DMA transactions without `spi_device_acquire_bus`. ESP-IDF therefore arbitrates a second device on `SPI2_HOST` | [`main/iis3dwb.cpp`](../../main/iis3dwb.cpp), [ESP-IDF SPI master, bus acquiring](https://docs.espressif.com/projects/esp-idf/en/release-v6.0/esp32s3/api-reference/peripherals/spi_master.html) |

Not verified: the Wio-SX1262 schematic, the SX1262 transmit current and whether the enclosure has card guides. The enclosure material was settled later the same day: plastic ([V1.1 plan](modular-sensor-pcb-v1.1.md#1-starting-point)).

## 4. Findings

### F1. The speed input is missing

The plan names torque, load and other measurements, but not speed. Bearing diagnosis needs the shaft speed: fault frequencies scale with it, and order analysis needs it when the speed varies. Load and torque mainly classify the operating state. Add protected pulse inputs with a switched sensor supply. One pulse per revolution is enough at steady speed; more pulses improve order analysis. A second channel gives the direction and a plausibility check.

The speed sensor connects through a 5-pin connector and is not available yet. Until its datasheet exists, keep the input stage flexible: population options for pull-up or push-pull, the threshold and the supply voltage, and a footprint for a TVS on every pin. Many industrial speed sensors need 10–30 V. In the battery build that means a boost converter that is off between measurements.

### F2. Mechanical coupling of the sensor

Both mounting holes sit at x = 9.75 mm, on the same short edge. If only these hold the board, it behaves like a cantilever. Estimate for bare 1.6 mm FR4 over 54.5 mm: first bending mode about 300 Hz, lower with the XIAO and the LoRa module on it. That is inside the measuring band.

- Place the IIS3DWB next to the fixing point, add fixing points around it, or screw the sensor board directly to the enclosure base.
- Check in the FreeCAD fit whether the enclosure has guides that hold the other edges.
- Decide how the enclosure is fixed to the machine. A soft fixing damps the kHz range in which bearing faults show.
- Add a tap or shaker test against a reference accelerometer up to 6 kHz to the bring-up.

### F3. Pin budget

The pin map in section 2 fits, but leaves no castellated pad. Anything slow (ID, enables, a slow ADC) belongs on I²C.

**Alternative for a later revision:** the carrier mates with the XIAO's B2B connector itself and carries its own SX1262 module. This frees about 12 GPIOs (IO10–IO18, IO21, IO47, IO48), including the 32 kHz crystal pins for a more accurate clock during deep sleep. It costs a harder mechanical stack (DF40 stack height against the XIAO mounting) and RF layout on the carrier.

### F4. LoRa kit and shared SPI bus

- **DIO1 (GPIO39) is not an RTC GPIO.** A LoRa reception cannot wake the ESP from deep sleep. LoRaWAN class A does not need that.
- **GPIO39–42 are the JTAG pins.** The project does not use JTAG.
- **Sourcing:** the module is sold only in the kit, which is a risk for a series.
- **Boot state:** pull-ups on both chip selects, so no device drives MISO before the firmware configures the bus.
- **Library:** the LoRa library must use the ESP-IDF SPI master driver as a second device on `SPI2_HOST`, not direct register access.
- **Timing:** in interval mode, measurement and transmission run one after the other. In continuous mode, measure the longest SX1262 transaction against the FIFO budget of about 12 ms ([blocking budget](../firmware/ressourcen-und-optimierung.md)).
- **Supply:** Wi-Fi and LoRa must never transmit at the same time. Wi-Fi peaks reach 340 mA on a 600 mA rail.

### F5. Measurement input and front ends

The carrier provides one generic measurement input. The front end sits on a plug-in assembly:

| Signal | Front end | Note |
| --- | --- | --- |
| Raw strain-gauge bridge (mV/V) | Ratiometric ADC close to the input, switched excitation | 350 Ω at 3.3 V draws about 9.4 mA. Reuse proven in-house bridge front-end know-how |
| ±10 V or 0–10 V | Divider and level shift, then the ADC | |
| 4–20 mA | Shunt and ADC | Needs a loop supply, unsuited to a later battery build |
| Digital (GSV, CAN, RS-485) | Transceiver and UART | No pin left in V1. Needs the B2B alternative of F3 |
| Pulse (speed) | Comparator or optocoupler with protection | On D0 |

For operating-state classification, 10–100 samples per second are enough. A dynamic torque analysis would need a fast ADC and is out of scope until requested. Vibration, speed and load run at the same time (answered 2026-12-18, [section 6](#6-open-questions-that-affect-the-board)). The pin map allows it.

### F6. Grounding and EMC of the external harness

TVS and series resistors on every external line, and the shield to the enclosure. A laptop on USB together with an externally powered torque sensor can form a ground loop. Decide before the schematic whether the measurement input needs galvanic isolation.

### F7. Sensor supply

Filter the IIS3DWB supply locally or give it its own LDO. Wi-Fi and LoRa transmit bursts on the shared 3.3 V rail must not reach the measurement in continuous mode.

### F8. SPI and test access

Footprints for 22–33 Ω series resistors at the master end of SCK, MOSI and the chip selects, and test points for SPI, I²C, the pulse input and the rails.

### F9. Keep firmware and documents aligned

The firmware should get one board definition that lists every pin, used by the drivers and by the diagram generator. When the carrier's pin map is fixed, update the [wiring table](../hardware/verdrahtung.md), the [XIAO pinout](../hardware/xiao-esp32s3-pinout.md) and `CONNECTIONS` in the diagram generator together, see [configuration](../config.md#change-the-sensor-pins).

### F10. Later battery variant (not V1)

Keep these in mind so the V1 pin map survives: a solar charger with a temperature sensor instead of the XIAO's charger, a fuel gauge on I²C, switched front ends, and access to the battery connection, since the XIAO's battery pads sit under the LoRa module.

### F11. CAD workflow

No objection. The KiCad-to-Altium import test before the design is the right order.

## 5. Additions to the bring-up

1. Current at the `VBUS` input: idle, capture, Wi-Fi connected, LoRa transmitting, deep sleep.
2. Wake by timer and by INT1.
3. Speed capture with a function generator at 5 V and 24 V levels, over the expected pulse frequency range.
4. Full-rate capture while the SX1262 transmits: FIFO, SPI and tag counters stay at zero.
5. Mechanical transfer against a reference accelerometer up to 6 kHz, in the enclosure and with the intended fixing.

## 6. Open questions that affect the board

The project owner keeps the full question list. These answers change the board:

1. Speed sensor: datasheet, pinout of the 5-pin connector, level, channels, pulses per revolution, supply voltage. Known: own sensor, 5-pin connector, connected by cable.
2. Torque and load sensor: type, output (bridge, voltage, current, digital), supply.
3. Cable length, connector and shielding at the enclosure.
4. How the enclosure is fixed to the bearing housing, its material and protection class.
5. Expected vibration and shock levels at the bearing housing. The IIS3DWB measures up to ±16 g and about 6 kHz.
6. Hazardous areas (Ex). A yes would change the whole design.

Answered on 2026-12-18: vibration, speed and load run at the same time on one node; the node sits on the stationary bearing housing of a machine shaft, not on a rail axle box; the battery build uses about 7 Ah.
