# Interval energy inputs

[Cycle budget](interval-energy-budget.md) · [Operating modes](intervallbetrieb-und-betriebsarten.md) · [PC benchmark](../../tools/research/interval_energy/bench.md) · [Model](../../tools/research/interval_energy/budget.py)

Checked on 2026-12-18 against the manufacturer documents named in each row. Status: **verified** means the value and its conditions were read in the cited document and page; **assumption** means no manufacturer or bench figure was found. These are inputs to a design estimate. The assembled battery node still needs a current trace ([measurement protocol](interval-energy-budget.md#6-measurement-protocol)).

## Where the current is measured

Use **either** a XIAO board figure at the battery pad **or** a sum of rail loads converted to the battery side for that phase, never both. A load on the 3.3 V rail costs `I_load × 3.3 V / (V_battery × efficiency)` at the battery. The model uses 3.7 V as the mean battery voltage and 90 % efficiency while awake (*assumption*, rounded down from the SGM6029 curve below) and 75 % at microamp loads (*assumption*, no curve below 1 mA). Board figures given at 3.8 V are converted at constant power.

## XIAO ESP32S3 board

[Seeed wiki, specification table](https://wiki.seeedstudio.com/xiao_esp32s3_getting_started/#specification), plain XIAO ESP32S3 column (not Sense, not Plus):

| State | Board current | Status |
| --- | ---: | --- |
| Type-C 5 V, operating | 19 mA | verified |
| BAT 3.8 V, operating | 22 mA | verified. Workload and clock unspecified |
| Modem sleep, 3.8 V | 27 mA | verified. Clock and duty pattern unspecified |
| Light sleep, 3.8 V | 2 mA | verified. Retention configuration unspecified |
| Deep sleep, 3.8 V | 14 µA | verified. The model's deep-sleep floor |
| Wi-Fi active | 100 mA | verified. Supply voltage not stated in the cell; the model takes 3.8 V. Used for connect and send |
| BLE active | 85 mA | verified, not used |

The Plus column differs (deep sleep 33.51 µA, light sleep 2.45 mA). Do not mix the columns.

The older [power page](energiesparmodus-und-sleep.md#1-where-the-current-goes) cites 61.5 mA (240 MHz, radio off) and 92.8 mA (Wi-Fi RX) at 3.7 V from the Seeed board datasheet 26.11.3, table 4-6. That PDF was too large to fetch and PartsPlan holds only a seven-page industrial sheet without the table, so these two values are **not verified**. The model does not use them.

### Power path and board revision

The [local XIAO schematic, sheet 4](../referenz/pdf/Seeed_XIAO_ESP32S3_Schaltplan.pdf#page=4) is titled *XIAO ESP32-S3-Sense*, **Rev V1.3, 2026-02-10**. Seeed's wiki links it as "XIAO ESP32S3_v1.4_SCH_260226", but the title block reads V1.3. The plain XIAO and the Sense share this sheet. **The revision of the board on the bench is not verified** (no board access); read it from the PCB silkscreen before relying on the parts below.

| Part | Value | Source | Status |
| --- | --- | --- | --- |
| Buck SGM6029CYG/TR to 3V3 | marked Imax 600 mA | schematic sheet 4 | verified |
| SGM6029 quiescent current | 2.3 µA typ., 5.5 µA max (power save, not switching); 2.8 µA switching; 8.5 mA forced PWM | [SG Micro SGM6029 Rev. A, Nov. 2022, p. 5](https://www.sg-micro.com/rect/assets/3323f5dc-718f-4b81-b820-398ddb702989/SGM6029.pdf#page=5); conditions 3.6 V in, **1.2 V out**, no load, 25 °C | verified |
| SGM6029C efficiency, 3.3 V out | about 92–94 % from 1 mA at 3.6–4.2 V in (90.5 % at 5 V); no point below 1 mA | same, p. 8 | verified (read from the curve) |
| SGM6029 at low battery | 100 % duty cycle: high-side switch stays on, also when VIN < VOUT | same, p. 16 | verified. The 3V3 rail then follows the battery minus the switch drop |
| Charger SGM40567-4.2XG/TR | 110 mA (`ICharge = 24000 / 220K`) | schematic sheet 4 | verified. The wiki's charge figures are ambiguous |
| SGM40567 battery leakage | 0.08 µA typ. without input; 0.2 µA when disabled | SG Micro SGM40567 Rev. A, Oct. 2022, p. 4 | verified |
| User LED D3 | 1.5 kΩ from 3V3 to GPIO21, lit when GPIO21 is low | schematic sheet 4 | verified. About 0.9 mA when on (2.0 V forward voltage is an *assumption*) |
| Charge LED CHG0 | red, 10 kΩ to VBUS | schematic sheet 4 | verified. Only lit with USB power |

The board figures above already include the buck, charger leakage and any memory current of Seeed's test configuration. The remaining deep-sleep gap of the board (14 µA against 7–8 µA for the chip plus 2.3–2.8 µA for the buck) is unexplained.

## ESP32-S3 chip

[Espressif ESP32-S3 Series Datasheet **v2.2**](https://documentation.espressif.com/esp32-s3_datasheet_en.pdf) (also in PartsPlan, `2d5a7cb7…`), the current edition on 2026-12-18.

**Table 5-9, pp. 67–68, "Current consumption in Modem-sleep mode"** (radio clock gated), typical mA at 3.3 V, all peripheral clocks disabled / enabled. The model uses the *enabled* column, single-core rows:

| CPU | Both cores idle (WAITI) | One core 32-bit access, other idle | One core 128-bit access, other idle | Both cores 32-bit |
| ---: | ---: | ---: | ---: | ---: |
| 80 MHz | 22.0 / 36.1 | 28.4 / 42.6 | 35.1 / 49.6 | 33.1 / 47.3 |
| 160 MHz | 27.6 / 42.3 | 39.9 / 54.6 | 54.4 / 69.2 | 49.6 / 64.1 |
| 240 MHz | 32.9 / 47.6 | 51.2 / 65.9 | 72.4 / 87.9 | 66.2 / 81.3 |

Status: verified. Footnote 3: flash access can add current (10 mA for 80 Mbit/s, 2-line SPI flash). The table does not cover octal PSRAM traffic, an FFT or SIMD loops. The model adds 5 mA for memory and board parts while awake (*assumption*).

- **Table 5-7, p. 66, Wi-Fi** (3.3 V, 25 °C, TX at 100 % duty, *peak* values): TX 802.11b 1 Mbps +21 dBm 340 mA, 802.11g 54 Mbps +19 dBm 291 mA, 802.11n MCS7 HT20 +18.5 dBm 283 mA, HT40 +18 dBm 286 mA; RX HT20 88 mA, HT40 91 mA. Verified. Use for peak and battery-impedance checks, not for averages.
- **Table 5-10, p. 68, low-power modes**: light sleep 240 µA (VDD_SPI and Wi-Fi off, GPIOs high impedance); deep sleep 7 µA (RTC memory on, RTC peripherals off) or 8 µA (both on); ULP-FSM 170 µA; ULP-RISC-V 190 µA; power off 1 µA. Footnote: add PSRAM current, **140 µA for 8 MB octal PSRAM at 3.3 V** (R8). Verified.
- **Table 1-1, p. 13**: the ESP32-S3R8 has 8 MB octal PSRAM at 3.3 V and is rated −40 to 65 °C; with PSRAM ECC 85 °C and 1/16 less usable PSRAM. Verified.
- **PSRAM in light sleep.** According to the help text of `CONFIG_ESP_SLEEP_PSRAM_LEAKAGE_WORKAROUND` (ESP-IDF 6.0.2 `esp_hw_support/Kconfig`, on by IDF default), the PSRAM supply is not lost in light sleep. The option itself only pulls the PSRAM CS pin up during sleep, at about 10 µA, so that floating pins neither select the PSRAM (large leakage) nor corrupt its data. Retention of the contents is implied, not stated. The datasheet's light-sleep row has VDD_SPI off, while its footnote says to add 140 µA for the R8 PSRAM; budget that. Seeed's 2 mA light-sleep figure for the board does not say what it includes. PSRAM contents are lost in deep sleep.

## ESP-IDF measurements

[ESP-IDF release-v6.0, low-power mode with Wi-Fi](https://docs.espressif.com/projects/esp-idf/en/release-v6.0/esp32s3/api-guides/low-power-mode/low-power-mode-wifi.html), ESP32-S3 at 160 MHz in a shielded box, supply voltage not stated. Verified:

| DTIM | Modem sleep | + DFS | Auto light sleep |
| ---: | ---: | ---: | ---: |
| 1 | 40.1 mA | 20.7 mA | 2.45 mA |
| 3 | 38.7 mA | 19.9 mA | 1.33 mA |
| 10 | 38.2 mA | 19.5 mA | 0.93 mA |

The model uses 2.45 mA on the 3.3 V rail for a connected node that waits for CAN Edge. **No Espressif figure for the Wi-Fi connect time was found.** The 3 s connect and 32 s CAN Edge wait come from the project's [plan](intervallbetrieb-und-betriebsarten.md#7-energy-low-battery-and-remaining-time) and [power page](energiesparmodus-und-sleep.md#6-effect-on-can-edge) (*estimates*). The [sleep modes page](https://docs.espressif.com/projects/esp-idf/en/release-v6.0/esp32s3/api-reference/system/sleep_modes.html) gives no deep-sleep wake latency either. The model's 0.35 s boot (0.15 s tuned) is an *assumption* to be measured.

[ESP-DSP benchmarks](https://docs.espressif.com/projects/esp-dsp/en/latest/esp-dsp-benchmarks.html), ESP32-S3 column, optimised assembly, `-O2`, in CPU cycles. Verified (documentation "latest"):

| Function | Size | Cycles |
| --- | --- | ---: |
| `dsps_fft2r_fc32` | 1024 points | 97,847 |
| `dsps_fft4r_fc32` | 1024 points | 64,482 |
| `dsps_fft2r_sc16` | 1024 points | 15,623 |
| `dsps_fir_f32` | 1024 samples × 256 taps | 443,671 |
| `dsps_dotprod_f32` | 256 | 432 |
| `dsps_dotprod_s16` | 256 | 307 |

No 2048- or 4096-point rows are published. [`budget.fft_ms`](../../tools/research/interval_energy/budget.py) scales the 1024-point figures by N log N (*assumption*).

## IIS3DWB

[ST DS12569 rev. 8, table 4, p. 6](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=6), 3.0 V and 25 °C. Verified:

| Value | Typ. | Max. | Note |
| --- | ---: | ---: | --- |
| Supply current at 26.667 kHz | 1.1 mA | 1.3 mA | characterization, not production tested |
| Power-down current | 5 µA | 16 µA | same |
| Turn-on time, power-down to valid data | 10 ms | – | |

After power-up the sensor loads its trimming in **10 ms maximum** and enters power-down; registers are not accessible meanwhile ([AN5444 rev. 3, §5.4, p. 20](../referenz/pdf/ST_AN5444_IIS3DWB.pdf#page=20), verified). Keeping the sensor supplied avoids that step. The model allows 20 ms for start-up and configuration (*assumption*). Using the 3.0 V currents at 3.3 V is an *assumption*. Note for firmware: the [current setup](../../main/iis3dwb.cpp) waits `pdMS_TO_TICKS(2) + 1` after enabling, which is shorter than the 10 ms turn-on time; in interval mode discard the first 10 ms of samples.

## LoRa: Wio-SX1262 and SX1262

**Module.** [SenseCAP Wio-SX1262 module datasheet V1.1, §3.3, p. 6](https://files.seeedstudio.com/products/SenseCAP/Wio_SX1262/Wio-SX1262_Module_Datasheet.pdf#page=6), 3.3 V. Verified: sleep **1.62 µA**, "Maximum operation current (Transmitter)" **125 mA** "@22dBm in 862-930MHz typical", and the same label for the receiver, **7.6 mA** at 125 kHz. The model uses these maximum-labelled typical values as the TX and RX currents. Supply 1.8–3.6 V, DC-DC mode, TCXO powered from DIO3, RF switch driven by DIO2 (p. 5). Whether the kit feeds the module from the XIAO 3V3 rail is **not verified**; the model assumes it does.

**Chip.** Semtech SX1261/2 datasheet; only **rev. 1.2, June 2019** was accessible (PartsPlan `644b55f3…`). Rev. 2.1 was not checked, so page numbers may shift. Conditions p. 15: VBAT = 3.3 V, 25 °C, TCXO and RF switch excluded. Verified:

| State | Typical | Source |
| --- | ---: | --- |
| Sleep | 160 nA cold, 600 nA warm, 1.2 µA warm with RC64k | table 3-5, p. 16 |
| Standby | 0.6 mA RC, 0.8 mA crystal | table 3-5 |
| RX LoRa 125 kHz | 4.6 mA DC-DC (5.3 boosted), 8.8 mA LDO | table 3-5 |
| TX, +22 dBm PA match | 118 / 102 / 95 / 90 mA at +22 / +20 / +17 / +14 dBm | table 3-6, p. 17 |
| TX, optimal PA settings | 84 / 58 / 45 mA at +20 / +17 / +14 dBm | table 3-6; PA from VBAT |
| Wake-up | sleep → standby 3.5 ms cold, 0.34 ms warm; standby → TX 105–126 µs | table 8-2, p. 53 |

Lowering the output power with the +22 dBm match still costs 90 mA at +14 dBm. The model's +14 dBm case assumes the optimal PA settings (45 mA) plus 2 mA for TCXO and switch (*assumption*).

**Time on air** (§6.1.4, p. 41 of rev. 1.2, verified): `T = 2^SF / BW × (N_preamble + 4.25 + 8 + ceil(max(8·PL + N_CRC − 4·SF + 8 + N_header, 0) / (4·SF)) × (CR + 4))`, with `4·(SF − 2)` in the denominator when low data rate optimisation is on. The model switches it on for symbols of 16.38 ms and longer (SF11 and SF12 at 125 kHz), as LoRaWAN does (*assumption*; the datasheet section does not state the rule). A 50-byte payload takes 97.5 ms at SF7 and 2.30 s at SF12.

## Battery

No cell is selected. The interval plan names about 7 Ah (uncommitted edit of [section 1](intervallbetrieb-und-betriebsarten.md#1-requirements) on 2026-12-18), possibly solar-charged, so the model assumes Li-ion 18650 cells: 2.6 Ah (one small cell), 3.5 Ah (one cell) and 7 Ah (two cells in parallel).

| Cell | Values | Status |
| --- | --- | --- |
| Samsung INR18650-35E, spec. ver. 1.1 (PartsPlan `ae67aed4…`) | minimum 3350 mAh at 0.2 C to 2.65 V; at −10 °C **40 %** relative capacity at 1 C discharge (p. 6); storage up to 1 year at −20 to 25 °C (p. 3); no self-discharge rate | verified |
| Panasonic NCR18650GA (PartsPlan `60772502…`, undated) | rated 3300, typical 3450 mAh; discharge −20 to +60 °C; about 2.93 Ah at −10 °C and 4 A (read from the graph, p. 3); no self-discharge rate | verified |
| 2.6 Ah cell | no manufacturer datasheet found | **assumption**: nominal 2.6 Ah |

- **Self-discharge 2 % per month** is an *assumption*: neither cell datasheet states a rate. It includes the cell's protection circuit, which the model therefore does not count again. The model applies it to the **remaining** charge (exponential loss, `self_discharge="proportional"`). Taking 2 % of the nominal capacity for the whole life (`"linear"`) is the conservative bound: at 7 Ah that is 0.19 mA, more than the whole tuned LoRa node at 1 h (0.12 mA). Calendar ageing is not modelled.
- **Usable share 85 %** at 20 °C is an *assumption*: the 3V3 rail drops out below about 3.3–3.4 V battery voltage, plus ageing margin. The −10 °C figure of the 35E (40 % at 1 C) is a worst case: the node draws well under 0.1 C on average but up to 340 mA peaks, so the cold derating needs a test at the planned temperature. The budget page shows a 60 % case.

## Carrier and battery hardware

No battery converter, fuel gauge or speed-sensor boost converter is selected. The [board review](../todo/modular-sensor-pcb-review.md) leaves the battery variant open, and the V1.1 rework plan (`docs/todo/modular-sensor-pcb-v1.1.md`, not yet committed on 2026-12-18) excludes battery and boost from V1.1. The model therefore uses *assumptions*: 5 µA for the carrier logic on 3V3 (TCA9536, TCA9517, 74LVC1G17, pull-ups) and 5 µA for battery hardware in sleep (fuel gauge, boost in shutdown; the cell's protection circuit is part of the self-discharge assumption). The IIS3DWB on the V1 daughterboard (`hardware/v1/README.md`, not yet committed) sits on 3V3 without a switch, so it stays in power-down at 5 µA during sleep. A 10–30 V speed sensor is not chosen; the model takes its supply power as a parameter (`encoder_w`).
