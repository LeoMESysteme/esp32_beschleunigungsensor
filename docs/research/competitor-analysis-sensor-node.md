# Competitor analysis: vibration sensor node

[Project overview](../../README.md) · [Competitor comparison](../competitor-comparison.md) · [Carrier Rev A](../../hardware/v1/README.md) · [Enclosure fit](../../hardware/v1/fit.md) · [Sensor node concept](../firmware/sensorknoten-konzept.md) · [V1.1 rework plan](../todo/modular-sensor-pcb-v1.1.md#6-product-goals-2026-12-18)

> **Status.** Survey of 2026-12-18, checked against carrier Rev A and the comparison on 2026-12-22. The product data in sections 2 and 6 are as found on 2026-12-18 and were not looked up again. Values of competitors are **what the vendors state**, not our measurements.

This report collects about 50 products with their dimensions, ranges, battery life and prices, and tests the claim that our node is "the smallest measuring amplifier on the market". Read it for the data behind a statement. For what we can and cannot do next to the others, read the shorter [competitor comparison](../competitor-comparison.md).

**Question:** which products compete with the ME-Meßsysteme vibration sensor node, is it the smallest measuring amplifier, and what should the next versions add?

- **The claim does not hold.** ME's own GSV-6BT (50 × 20 × 17 mm, 17 cm³), FUTEK's USB225 (12.6 cm³) and several IO-Link vibration sensors (6–8 cm³) are much smaller housed products. ME's GSV-6CPU board (19 × 14 mm) and MicroStrain's SG-Link-200-OEM (41.3 × 29 mm, bridge plus RPM input plus radio) are smaller than our 47.5 × 29.5 mm carrier.
- **A narrower claim is not ready either.** No compact product in this survey combines wideband 3-axis vibration, speed **and** load. Carrier Rev A does not do it either: it takes the vibration sensor **or** a strain-gauge bridge. Vibration plus a physical speed input remains as a possible claim, once that input is built and has firmware ([section 3.3](#33-verdict)).
- **What sets us apart:** an open data path without subscription, a learned baseline with raw data on the device, and the planned speed input. **The largest gaps** are robustness (IP rating, mounting, temperature), battery operation, measuring range and commissioning.

> [!NOTE] What changed after the survey
> - **SKF Axios** costs €1,757 per 5-pack including a 5-year cloud subscription, or €1,825 excluding VAT, not about US$1,250.
> - **ifm VVB30x**, a 3-axis sensor with bearing analysis on the device, was missing here. It weakens the statement that diagnosis on the node is rare.
> - **SKF IMx-1** records a waveform weekly and measures more often on alarm.
> - **Siemens SIMOTICS CONNECT 400:** partial data are now available.
> - **Our node:** the V1 draft described on 2026-12-18 (LoRa kit, plug-in vibration board, J2 and J3) was replaced by carrier Rev A. [Section 1](#1-our-node) shows both.
>
> Sources and details are in the [comparison, section 2.4](../competitor-comparison.md#24-new-since-the-analysis-of-2026-12-18).

## Conventions

- **n/p** = not published.
- **(s)** = value from a search-engine excerpt of the cited page, because the page itself could not be fetched. Confirm (s) values before quoting them externally.
- **≈** = volume computed from published outer dimensions (box or cylinder, connectors excluded unless stated).
- Prices are list or distributor prices at quantity 1, net where stated.
- Temperature ranges with a negative lower limit are written "−40 to 85 °C"; other ranges use an en dash.

The research was split into three parts and reviewed here. Values were not independently re-measured.

## 1. Our node

None of these nodes exists as a product. The bench prototype consists of ST evaluation boards and a XIAO ESP32S3.

| Property | V1 draft, 2026-12-18 | Carrier Rev A (draft), 2026-12-22 | Source |
| --- | --- | --- | --- |
| Dimensions | Enclosure body **60.0 × 35.0 × 22.0 mm (46.2 cm³)**, **80.1 mm** over the lid's mounting ears (envelope 62.2 cm³). Carrier 52.6 × 29.5 mm (54.5 mm before the USB-C rework), vibration PCB 9.9 × 26.3 mm | Same enclosure, carrier **47.5 × 29.5 mm**. The vibration sensor is in an external head, the battery is external. Neither is in these dimensions, nor are cables and connectors | [Section 3](#3-size-check-is-it-the-smallest-measuring-amplifier), [fit](../../hardware/v1/fit.md) |
| Sensor | ST IIS3DWB MEMS, 3 axes, ±2/4/8/16 g, about 6.3 kHz bandwidth, fixed 26.667 kHz ODR, resampled to 10 kHz on the node | Same, on an M8 cable of up to 30 cm. A second build measures a strain-gauge bridge **instead** | [Concept](../firmware/sensorknoten-konzept.md#4-signal-chain-26667-khz-to-10-khz) |
| Speed and load | J3: two pulse tracks for a remote speed sensor. J2: digital load port | P1: two pulse tracks, for 5 V encoders as drawn. No load input beside the vibration sensor. No firmware for either | [Connectors](../../hardware/v1/README.md#connectors) |
| On-node processing | 1 s statistics, Welch spectrum, learned band with events and raw clips | Same firmware. Order analysis on trial in the firmware, off after every start | [Event detection](../firmware/ereigniserkennung.md), [bearing diagnosis](../bearing-diagnosis.md) |
| Interfaces | USB-C (data and shell), Wi-Fi TCP, LoRa SX1262 hardware without firmware, BLE unused | USB-C and Wi-Fi TCP. **No LoRa module.** BLE unused, no CAN bus | [USB interfaces](../usb-schnittstellen.md), [Wi-Fi TCP](../wifi-tcp.md) |
| Power | USB 5 V only | USB, or an external battery through a buck-boost converter; battery operation is not tested. *Model* for 7 Ah over Wi-Fi: about 4 months at 10 min with today's firmware, 0.8–0.9 years with all planned savings, 1.7–2.4 years at 1 h | [Interval energy](../firmware/interval-energy-explained.md) |
| IP, temperature | IP rating not established, open 13 × 7 mm USB-C opening. ESP32-S3R8 limits the ambient to 65 °C (85 °C with PSRAM ECC). IIS3DWB to 105 °C. No Ex rating | Not rated: 9.2 × 3.5 mm USB-C opening with an optional silicone cap, two cable grommets. Same 65 °C limit | [Fit](../../hardware/v1/fit.md#usb-c-access) |
| Price | Not set. Key parts: XIAO ESP32S3 + Wio-SX1262 kit US$9.90 at launch [N1] (DigiKey NL €15.21 [N2]), IIS3DWB budgetary US$10.78 at 1k [N3] (about US$20 at qty 1 [D35]) | Not set | |

## 2. Competitor survey

### 2.1 Wireless condition-monitoring nodes

| Product | Dimensions (mm) | Volume (cm³) | Sensor, range, bandwidth, sampling | Axes | Speed / load / other inputs | On-node processing | Interfaces | Power, battery life | IP, temperature | Price |
|---|---|---|---|---|---|---|---|---|---|---|
| SKF Enlight Collect IMx-1 [W1] | Ø33.7 × 78.2; 142 g | ≈70 | Type n/p; acc. 10 Hz–10 kHz, 50 g; Fmax 50 Hz–10 kHz, up to 6400 lines (fw v1.1: 10 kHz, 1600 lines) | n/p | Temperature. Speed/phase only on the gateway, "planned" | Overall values, alarms, waveform on anomaly | 2.4 GHz mesh, NFC/BLE commissioning, gateway Wi-Fi/LAN/LTE | Li-SOCl₂, 4–8 years (overall every 8 h, weekly waveform) | IP69K, −40 to 85 °C, Zone 1 applied for | n/p |
| SKF Axios [W2] | 52.8 × 43.0 × 24.9; 54 g | ≈57 | 3-axis MEMS, 16 g, 6 kHz, 26.7 kHz | 3 | Temperature | Hourly measurement; ML baseline and ISO 20816-1 zones in the cloud | BLE 5 to gateway (50 sensors), NFC | Lithium primary, 5 years at 1/h | IP69, −20 to 80 °C | ≈US$1,250 per 5-pack incl. subscription (s) [W3]; corrected on 2026-12-21, see the note above |
| Schaeffler OPTIME 3/5 [W4][W5] | 86.0 (incl. bolt) × 32.6 × 30.6; 100 g | ≈86 | ±2–16 g; 10 Hz–3 kHz (OPTIME 3) / 10 Hz–5 kHz (OPTIME 5); sampling n/p | 3 | Temperature | KPIs (RMS, kurtosis, ISO velocity, demodulation) every 4 h, waveform daily; diagnosis in the cloud | Wirepas mesh 2.4 GHz, NFC; gateway 2G/LTE-M/Wi-Fi/Ethernet | Li-SOCl₂, up to 5 years | IP69K, −40 to 85 °C | n/p |
| ABB Ability Smart Sensor, standard [W7] | 75 × 58 × 33; 130 g | ≈144 | Acc. 16 g, 0.1 Hz–1.5 kHz; magnetometer to 250 Hz; microphone 100 Hz–80 kHz | 3 | Speed, supply frequency, power, starts derived from internal sensors [W6] | Health indices (bearing, misalignment), cloud subscription | BLE 5.0, gateway | AA, up to 5 years | IP66/67, −40 to 85 °C, Ex ia | n/p |
| ABB Ability Smart Sensor, high performance [W7] | 82 × 69 × 45; 185 g | ≈255 | As standard plus Z channel 50 g, 100 Hz–20 kHz | 3 (+HF) | As standard | As standard | BLE 5.0 | C cell, up to 15 years | IP66/67, −40 to 85 °C, Ex ia | n/p |
| Siemens SITRANS MS200 [W8] | Ø46 × 82 | ≈136 | 3-axis, ±4/16 g, 15 Hz–3.3 kHz, 6.6 kHz sampling | 3 | Temperature, on/off detection | Anomaly detection in the cloud (SCM IQ) | BLE 5.0 to CC220 gateway (8 sensors) | Replaceable 2.6 Ah, 2–5 years | IP69, −30 to 80 °C | ≈US$418 surplus reseller (s) [W10] |
| Emerson AMS Wireless Vibration Monitor [W21] | 54.3 base × 97.5 high | ≈225 | Z: 80 g, Fmax 20 kHz, 51.2 kHz sampling; X/Y: 16 g, 1 kHz; PeakVue | 3 | Temperature; speed from vibration plus nameplate | 13 trend values with alarms, PeakVue Plus severity, spectra to 1600 lines | WirelessHART | 3–5 years (13 values/h, 4 waveforms/day) | IP66, −40 to 85 °C, Ex ia | n/p |
| Banner QM30VT3 + Q45 node [W17][W18] | n/p | n/p | ±16 g, 6 Hz–5.3 kHz (s) [W20], 26.8 kHz | 3 | Temperature | Enveloping, VIBE-IQ baseline learning and thresholds on the sensor | Modbus RS-485, IO-Link; Q45 radio 900 MHz/2.4 GHz | Q45 battery radio > 24 months | QM30VT3 −40 to 105 °C; Q45 IP67 | QM30VT3-MQP (wired) US$325 [W18] |
| Fluke 3563 (discontinued) [W22] | Ø68 × 53.4; 200 g | ≈194 | Z piezo 50 g, 2 Hz–10 kHz; X/Y MEMS 16 g, 1 kHz; 24 bit | 3 | Temperature | Overall values and waveforms; analysis in the cloud | 2.4 GHz to 3503 gateway | ≥ 1 year (10 min overall, hourly waveform) | IP67, −20 to 85 °C | n/p |
| Petasense VM4 / VM4 Pro [W12][W13] | 90 high × Ø38.7 | ≈106 | 3-axis MEMS, ±2–16 g, 2–6000 Hz, 26.7 kHz | 3 | Magnetometer (Pro: variable speed), temperature | Spectrum averaging, triggered sequences | Wi-Fi 2.4 GHz (802.1X); BLE on Pro | 2 × CR123A, 1–2 years at 8/day (pre-release sheet); 5 years in marketing | IP67, −40 to 80 °C, Class I Div 2 | n/p |
| KCF Wireless HD Vibration Sensor [W14] | n/p | n/p | "Full spectrum", values n/p | n/p | n/p | Data up to every minute | Proprietary link to base station | Up to 5 years at 10 min | Class I Div 2 | US$199 trial program |
| Treon Industrial Node X Ex [W23][W24] | 79.6 × 43.6; 206 g | ≈119 | ±2–16 g, 6.3 kHz (mounting dependent), 26.667 kHz, wake-up accelerometer | 3 | Magnetometer (RPM from synchronous speed), temperature | RMS, peak, crest, kurtosis, FFT 800–6400 lines; envelope planned | Wirepas mesh, NFC | Replaceable Li-SOCl₂, up to 5 years | IP69K, −40 to 85 °C, Ex ia | n/p |
| Augury Halo R4010 [W26] | 60 × 52; 176 g | ≈127–147 | Triaxial ±60 g, 8 kHz | 3 | Magnetometer, surface and ambient temperature | Edge AI, adaptive sampling, sensor fusion | BLE + NFC to gateway | 3–5 years, replaceable | IP66/68/69K, −40 to 85 °C | n/p (service) |
| Erbessd Phantom Gen 3 [W28][W29] | 47 × 33; 185 g | ≈40 | MEMS ±8/16/32 g, X/Y 10 kHz, Z 5.1 kHz, 25.6 kHz, up to 12,800 lines | 3 | n/p | Data up to every minute | BLE 5.0, 100 m | CR2477, "65,000 measurements" | IP69, −40 to 80 °C | from US$399.95 [W29] |

### 2.2 Wired sensors, diagnostic electronics, reference designs and DAQ front ends

| Product | Dimensions (mm) | Volume (cm³) | Sensor, range, bandwidth, sampling | Axes / channels | Speed / load / other inputs | On-node processing | Interfaces | Power, battery life | IP, temperature | Price |
|---|---|---|---|---|---|---|---|---|---|---|
| ifm VVB001 [D1] | Ø22 × 63.6 (incl. M12); 116 g | ≈24 | MEMS 0–50 g, 2 Hz–10 kHz | 1 + temperature | none | v-RMS, a-RMS, a-peak, crest; switch points | IO-Link, 2 switching outputs | 18–30 V, < 50 mA | IP67/68/69K, −30 to 80 °C | €464.04 net [D8] |
| ifm VSE100 + VSA001 [D3][D4] | 114.2 × 50 × 105.3 (DIN rail) | ≈601 | 4 dynamic inputs (VSA/IEPE/4–20 mA), 0.1 Hz–12 kHz, 100 kS, 16 bit | 4 | **2 HTL pulse inputs 0.1 Hz–100 kHz (speed) or 4–20 mA / 0–10 V**; 8 DIO | Up to 104 diagnostic values (unbalance, bearing, gear), history memory [D5] | Ethernet TCP/IP, analog/digital out | 24 V, 200 mA | IP20, 0–70 °C | €1,123.85 net [D9] + VSA001 £224.59 [D10] |
| ifm VSE151 [D2] | as VSE100 | ≈601 | as VSE100 | 4 | 2 HTL pulse or 4–20 mA | as VSE100 | Ethernet, EtherNet/IP | 24 V | IP20, 0–60 °C | n/p; discontinued 2027-03-31 |
| Balluff BCM0001 [D11] | 20 × 10 × 32; 30 g | ≈6.4 | MEMS 16 g, 2 Hz–3.2 kHz, 6.4 kHz | 3 + temperature | none | RMS, p-p, crest, skew, kurtosis, ISO 10816-3 zones, alarms | IO-Link | 18–30 V, 10 mA | IP67/68/69K, 0–70 °C | €464.95 net (s) [D12] |
| SICK MPB10 [D13] | 10 × 28 × 28 | ≈7.8 | ±8 g, 0.78 Hz–3.2 kHz; shock 200 g | 3 + 3 shock + temperature | external trigger | Statistics, frequency analysis, band-pass, ISO 10816-3, teach-in reference, raw data | IO-Link, switching output | 10–30 V, < 350 mW | IP68, −40 to 80 °C | €330.97 net (s) [D14] |
| Hansford HS-420 [D15] | hex 22.9 A/F × 55.9 | ≈25 | Piezo 50 g, 10 Hz–1 kHz | 1 | none | RMS velocity to 4–20 mA | 4–20 mA loop | 15–30 V loop | IP67, ≈ −25 to 120 °C | n/p |
| SKF Multilog IMx-8 / IMx-16Plus [D16][D18] | 104 × 172 × 40 | ≈716 | DC–40 kHz, 102.4 kHz sampling | 8 / 16 | **2 / 4 tacho inputs, 0.1 Hz–20 kHz** | Synchronous sampling, alarms, event captures, 4 GB | Ethernet, Modbus, RS-485, USB, BLE; LTE/Wi-Fi (16Plus) | PoE or 22–50 V | DIN rail, −40 to 70 °C | n/p |
| ADI ADcmXL3021 module [D19][D20] | 23.7 × 27.0 × 12.4 (s) | ≈7.9 | MEMS ±50 g, DC–10 kHz, 220 kSPS (s) | 3 | none | 2048-bin FFT per axis, averaging, 6 spectral alarms per axis | SPI | 3.3 V, 31.6 mA | −40 to 105 °C | €321.52 net [D20] |
| ADI Voyager4 kit [D21][D24] | Ø46 × 77, M6 stud | ≈128 | ADXL382 ±15/30/60 g, 8 kHz; ADXL367 wake-up | 3 | none | Edge AI on MAX78000 | BLE, USB | 1500 mAh, ≈2 years at hourly AI | n/p | €476.35 net [D24] |
| ST STWIN.box (STEVAL-STWINBX1) [D29][D31] | n/p | n/p | **IIS3DWB** + ISM330DHCX (ML core), microphones to 80 kHz, more sensors | 3 (+) | 34-pin expansion | STM32U585, ML core, data logging | BLE, Wi-Fi, NFC, RS485, USB-C, microSD | 480 mAh LiPo | n/p | US$143.89 [D31] |
| TI TIDA-01469 [D36] | n/p | n/p | Analog accelerometer, 20 ksps | 1 + temperature | none | 2k FFT on node, wake-up | BLE or Sub-1 GHz | CR2032, 10-year claim | n/p | free design |
| MCC 172 HAT [D38][D39] | 65 × 56.5 × 12 (board) | ≈44 + Pi | 2 × IEPE, 24 bit, 51.2 kS/s, ≈23 kHz | 2 | trigger input only | none (raw samples) | SPI to Raspberry Pi | 5 V, 100 mA | 0–55 °C | US$409 [D39] |
| Digiducer 333D01 [D40][D41] | hex 25.4 A/F × 66; 131 g | ≈37 | Piezo ±20 g, 2 Hz–8 kHz, 24 bit, up to 48 kHz | 1 | none | none (USB audio class) | USB | USB, 45 mA | −10 to 70 °C | US$1,233.67 [D41] |

### 2.3 Compact measuring amplifiers

ME's own GSV products are the internal reference. Only the smallest or most relevant product per maker is listed.

| Maker | Product | Dimensions (mm) | Volume (cm³) | Input, channels | ADC, sampling, bandwidth | Extra inputs | On-device processing | Interfaces | Power, battery | IP, temperature | Price |
|---|---|---|---|---|---|---|---|---|---|---|---|
| ME | GSV-6CPU [A5] | 19 × 14 × 4, board | ≈1.1 | 1 full bridge + 5 × 0–3 V | 16 bit, 16.7 kHz (6 ch), data to 25 kHz | tare/scale inputs, 3 threshold outputs | TEDS, tare, scaling | UART, SPI, CAN (no transceiver), analog out | 3.6–5.5 V, 33 mA | IP00, −40 to 125 °C | n/p |
| ME | GSV-5L [A1] | 23 × 20 × 6, board | ≈2.8 | bridge, 1 ch | analog, 250 Hz (options to 10 kHz) | tare | tare | ±10 V | 10–28 V | −40 to 85 °C | n/p |
| ME | **GSV-6BT** [A6] | **50 × 20 × 17, potted** | **≈17** | 6 bridge or 0–10 V | 16 bit, 50 kHz sampling, data 1–500/s | **ch 7 incremental encoder / pulse** | TEDS, thresholds, microSD logger with RTC | Bluetooth 4.0 (SPP + LE) | Li-ion, 0.7–130 mA | IP20/IP44, −20 to 85 °C | n/p |
| ME | GSV-6K [A7] | Ø20 × 70 | ≈22 | bridge, 1 ch | 16 bit, 50 kHz, data to 25 kHz | tare/scale lines | TEDS, IIR filter | ±10 V / 4–20 mA (M12) | 12–24 V | IP66, −25 to 85 °C | n/p |
| ME | GSV-1M [A3] | 55 × 36 × 17, potted | ≈34 | bridge, 1 ch | analog, 250 Hz | tare | tare | ±10 V (M8) | 11–26 V | IP67, −40 to 85 °C | n/p |
| ME | GSV-1A [A4] | 58 × 64 × 35, aluminium | ≈130 | bridge, 1 ch | analog, 250 Hz | tare | tare | ±10 V | 11–29 V | IP66, −40 to 85 °C | on request [A16] |
| ME | GSV-4BT M12 [A8] | 120 × 80 × 55 | ≈528 | 4 × SG / 0–5 V / PT1000 | 16 bit, 500 Hz data | 4 DIO | tare | Bluetooth 2.0 | battery | IP65, −40 to 85 °C | n/p |
| HBK | ClipX BM40 [A17] | 100 × 25 × 118 | ≈295 | SG and others, 1 ch | 32 bit, 19.2 kS/s, 3.8 kHz | 4 DIO | calculated channels, limits, TEDS | Ethernet and fieldbuses | 24 V | IP20, −20 to 60 °C | n/p |
| HBK MicroStrain | G-Link-200 [A19] | 46.6 × 43 × 44; 122 g | ≈88 | triaxial MEMS ±2–40 g | 20 bit, to 4096 S/s, DC–1 kHz | temperature | velocity, RMS, crest, event triggers | 2.4 GHz LXRS | 3 × ½AA or 3.3–5.5 V | IP67, −40 to 85 °C | n/p |
| HBK MicroStrain | SG-Link-200-OEM [A21] (s) | 41.3 × 29.0 × 5.9, board | ≈7.1 | 1 bridge + 1 single-ended | 24 bit, to 1024 Hz | **digital RPM / pulse input** | n/p | 2.4 GHz LXRS | 3.3–30 V | −40 to 105 °C; **discontinued** | n/p |
| Mantracourt | DSCUSB [A23] | 70.5 × 51 × 20 | ≈72 | bridge, 1 ch | 200 S/s | – | linearisation | USB | USB, 68 mA | IP50, −40 to 85 °C | n/p |
| Mantracourt | ICA1H [A24] | Ø19.5 × 7.6, board | ≈2.3 | bridge, 1 ch | analog, DC–1 kHz | – | – | 0.1–10.1 V | 13–30 V | −40 to 85 °C | n/p |
| Mantracourt | T24-ACMi [A25] | 80 × 62 × 34 | ≈169 | bridge, 1 ch | 16 M counts | – | low-power mode | 2.4 GHz T24, 800 m | 2 × AA: 2 years at 12 sessions/day | IP67, −20 to 55 °C | n/p |
| FUTEK | **USB225** [A28][A29] | 60.9 × 26.6 × 7.8; 20 g | **≈12.6** | bridge, 1 ch | 32 bit, to 4.8/38.4 kSPS, to 7.74 kHz | PT1000 (Elite) | TEDS, shunt cal | USB 2.0 | USB, 32 mA | IP50, −20 to 80 °C | n/p |
| FUTEK | USB520 [A30] (s) | 96.5 × 60.2 × 26.7 | ≈155 | mV/V, ±10 V, 0–20 mA | 24 bit, 4.8 kSPS | **TTL encoder input** | n/p | USB 2.0 | USB | n/p | n/p |
| burster | 9206 [A31] (s) | 115 × Ø25 | ≈57 | bridge | 24 bit, 1200/s | – | n/p | USB | USB | IP67 | n/p |
| burster | 9235 [A32] (s) | 62 × 55 × 16 | ≈55 | bridge | n/p | n/p | n/p | analog | n/p | IP40 | n/p |
| Kistler | 5073B111 ICAM-B [A34] | n/p | – | charge, 1 ch | to 20 kHz | – | n/p | ±10 V, Ethernet | n/p | IP50 | on request |
| PCB Piezotronics | 480C02 [A36] (s) | 100 × 74 × 56 | ≈414 | ICP/IEPE, 1 ch | n/p | – | – | BNC | 3 × 9 V, ≈100 h | 0.3 kg | n/p |
| KMT | T1-PCM-STG [A37] | 35 × 24 × 14 | ≈11.8 | bridge, 1 ch | 16 bit, 0–1.2 kHz | – | auto-zero | inductive rotor telemetry | inductive | IP65, −40 to 85 °C | n/p |
| BeanAir | BeanDevice AX-3D [A39] | 100 × 55 × 21 | ≈116 | triaxial accelerometer ±2/10 g | to 3 kSPS, 0–800 Hz (s) | – | logger, thresholds, optional FFT | IEEE 802.15.4 | Li-ion 1.25 Ah | IP67, −20 to 65 °C | n/p |
| Phidgets | DAQ1500 [A40] | n/p | – | bridge, 2 ch | 24 bit, 50 S/s | – | – | VINT | from hub | −40 to 85 °C | US$35.00 |

Further products (GSV-1L, GSV-15L, GSV-6L, GSV-11H, GSV-1H, GSV-1A4, GSV-2MSD-DI, GSV-8DS, QuantumX MX1615B, G-Link-200-OEM, SG-Link-200, T24-SAf, Interface WTS-AM-1F, burster 9250, Kistler LabAmp 5165A, KMT TEL1-PCM Flex, PhidgetBridge 1046, Loadstar DI-1000U) were checked. They are either larger than the entries above or duplicate them; their sources are listed in [section 6](#6-sources).

### 2.4 What the survey shows

- **The sensor is not a differentiator.** Petasense VM4, Treon Node X, SKF Axios and Banner QM30VT3 publish the IIS3DWB's figures (26.7 kHz, ±2–16 g, 0.061 mg/LSB, 75 µg/√Hz). That they use the same chip is an inference from matching figures, not a vendor statement. ST itself ships the IIS3DWB in the US$144 STWIN.box kit.
- **Nobody compact measures speed or load.** Speed comes from a magnetometer (ABB, Treon, Petasense, Augury) or from vibration plus nameplate speed (Emerson). SKF lists a speed input on the IMx-1 gateway as "planned". Physical tacho inputs exist only in DIN-rail electronics (ifm VSE, SKF IMx) of 600–716 cm³ costing over €1,100 before sensors. ME's GSV-6BT and the discontinued SG-Link-200-OEM combine a bridge and a pulse input, but neither measures wideband vibration.
- **Bandwidth and range: we are mid-field.** Premium nodes add a high-frequency channel (Emerson 20 kHz at 80 g, ABB HP 20 kHz at 50 g, SKF IMx-1 10 kHz at 50 g, Augury 8 kHz at 60 g, ADcmXL3021 10 kHz at 50 g). Low-cost nodes stop at 1.5–5 kHz. The IIS3DWB's ±16 g clips on impacts earlier than most.
- **On-node diagnosis is not common.** Most vendors compute KPIs on the node and do baselines or ML in their cloud (Axios, MS200, OPTIME, Augury). Baselines on the device: Banner VIBE-IQ, SICK MPB10 teach-in, Emerson PeakVue Plus, Augury edge AI. Our baseline v2 with raw clips is in this group. The ifm VVB30x, found later, computes bearing indicators on the sensor too.
- **Ecosystems are closed.** Most nodes need the vendor's gateway, cloud and subscription. Open exceptions are Banner (Modbus, IO-Link), Emerson (WirelessHART), the IO-Link sensors and the DAQ front ends.
- **Robustness is the entry ticket.** Nearly every competitor is IP67–IP69K, −40 to 85 °C, stud-mounted on a metal base. Several have Ex ia (ABB, Emerson, Treon X Ex).
- **Battery life claims are 3–5 years** (SKF IMx-1 4–8 years, ABB HP up to 15 years) at hourly or slower intervals. Wi-Fi nodes do worse (Petasense 1–2 years in the pre-release sheet, Fluke ≥ 1 year).
- **Commissioning is a phone tap.** NFC plus an app (SKF, Schaeffler, ABB, Treon, Augury), self-organising meshes, or Petasense's optical Wi-Fi provisioning.
- **Published prices** cluster at US$250–465 per sensor: Axios ≈US$250 in a 5-pack with subscription (s, corrected to about €350–365 on 2026-12-21), Banner QM30VT3 US$325, SICK MPB10 €331, Erbessd US$400, ifm VVB001 €464, Balluff BCM0001 €465. The big vendors publish no prices.

## 3. Size check: is it the smallest measuring amplifier?

### 3.1 Our dimensions, measured

Measured on 2026-12-18 with the V1 draft. Rev A uses the same enclosure, so the volumes still apply, but the sensor now sits in a separate head outside.

The brief gave the GSV-32L4 enclosure as about 82 × 52 × 25 mm. The committed enclosure STEP files do not confirm that. FreeCAD 26.3 tight bounding boxes (`optimalBoundingBox`) of [case_bottom.step, case_lid.step and case_gasket_screws.step](../../hardware/v1/3d/enclosure/), which [make_parts.py](../../hardware/v1/3d/make_parts.py) cut from the company assembly model, give:

| Part | x × y × z (mm) |
| --- | --- |
| Case bottom | 60.00 × 35.00 × 16.90 |
| Lid with mounting ears | 80.12 × 35.32 × 6.00 |
| Gasket and lid screws | 58.20 × 33.20 × 11.25 |
| **Closed enclosure** | **80.1 × 35.3 × 22.0** (62.2 cm³ envelope), body without ears **60.0 × 35.0 × 22.0** (46.2 cm³) |

The carrier (54.5 × 29.5 mm at the time, 52.6 mm long since the USB-C rework) matches [fit.md](../../hardware/v1/fit.md), and the V1 assembly STEP measures 55.0 × 29.5 × 10.7 mm. The 82 mm figure is probably the lid length over the ears. The 52 and 25 mm figures could not be traced to these files. Cable glands, the J3 speed connector, the antenna and the separate battery enclosure are not part of these dimensions; a sold product would add at least the connector and antenna.

### 3.2 Ranking

Housed products by volume, smallest first (body volume for our node):

| # | Product | Volume (cm³) | What it measures |
| --- | --- | --- | --- |
| 1 | Balluff BCM0001 | 6.4 | 3-axis vibration, 3.2 kHz, IO-Link |
| 2 | SICK MPB10 | 7.8 | 3-axis vibration and shock, IO-Link |
| 3 | ADI ADcmXL3021 | 7.9 | 3-axis vibration module, SPI |
| 4 | KMT T1-PCM-STG | 11.8 | 1 bridge, rotor telemetry |
| 5 | FUTEK USB225 | 12.6 | 1 bridge, USB |
| 6 | **ME GSV-6BT** | **17.0** | 6 bridge + encoder, Bluetooth, logger, battery |
| 7 | ME GSV-6K | 22.0 | 1 bridge, analog |
| 8 | ifm VVB001 | 24.2 | 1-axis vibration, IO-Link |
| 9 | ME GSV-1M | 33.7 | 1 bridge, analog |
| 10 | Erbessd Phantom Gen 3 | ≈40 | 3-axis vibration, BLE, battery |
| 11 | **ME sensor node (body)** | **46.2** | 3-axis vibration, USB, Wi-Fi; speed input planned. Battery and sensor head are outside |
| 12 | burster 9235 / 9206 | 55–57 | 1 bridge |
| 13 | SKF Axios | ≈57 | 3-axis vibration, BLE, battery |
| – | ME sensor node (with ears) | 62.2 | |
| 14 | SKF IMx-1 | ≈70 | vibration, mesh, battery |
| 15 | Mantracourt DSCUSB | 71.9 | 1 bridge, USB |
| 16 | Schaeffler OPTIME | ≈86 | 3-axis vibration, mesh, battery |
| 17 | MicroStrain G-Link-200 | 88.2 | 3-axis vibration, 1 kHz, radio, battery |

Board level: ME's GSV-6CPU (266 mm²), GSV-6L, GSV-5L, GSV-15L, Mantracourt ICA1H and T24-SAf, MicroStrain G-Link-200-OEM (1105 mm²) and SG-Link-200-OEM (1198 mm²) are all smaller than our carrier. That was 1552 mm² on 2026-12-18 and is about 1400 mm² (47.5 × 29.5 mm) in Rev A, so the order has not changed.

### 3.3 Verdict

| Claim | Holds? | Why |
| --- | --- | --- |
| "Smallest measuring amplifier on the market" | **No** | At least ten housed amplifiers and sensors are smaller, three of them ME's own (GSV-6BT, GSV-6K, GSV-1M). Our node is about 2.7 times the volume of the GSV-6BT. |
| "Smallest amplifier board" | **No** | The GSV-6CPU has about a fifth of the carrier's area. The SG-Link-200-OEM combines bridge, RPM input and radio on 41.3 × 29 mm. |
| "Smallest wireless vibration node" | **No** | Erbessd Phantom Gen 3 (≈40 cm³) is smaller. SKF Axios is about the same as our envelope with ears but includes its battery. |
| "Smallest node that measures 3-axis vibration to 6 kHz together with shaft speed and load" | **Not with Rev A** | No product in this survey combines the three, and neither does Rev A: a node measures vibration or a strain-gauge bridge. On 2026-12-18 this row said "probably yes", because the V1 draft had both ports. |
| "Smallest node that measures 3-axis vibration to 6 kHz together with shaft speed" | **Possible, not yet** | No compact product with a physical speed input was found; comparable functions need DIN-rail electronics of 600–716 cm³ plus separate sensors. Our speed input is a board draft without firmware, and the 6 kHz of the mounted sensor are not measured. The volume excludes battery, sensor head and connectors, so state what is included. |

Claims of being the smallest must be provable under German unfair-competition law (UWG §5), so a qualified claim with a stated survey date and scope is safer than a superlative. Before external use, extend the search to further condition-monitoring makers not covered here (for example Wilcoxon, Waites, Hansford wireless and Asian OEMs). This is a general caution, not legal advice.

## 4. Differentiators and gaps

### 4.1 Differentiators to build on

1. **Speed on the node (planned).** A real encoder input allows order tracking and bearing defect frequencies at the actual speed. Compact competitors estimate speed from a magnetometer at best. A load input beside it would allow baselines per load state, but Rev A cannot measure load and vibration on one node. Our detection work already needs this: the [load-cycle notes](../../TODO.md) and the [detection architecture](../firmware/detection-architecture.md) call for operating states.
2. **Open data path without subscription.** Raw data over USB and TCP, a documented frame format, the shell, GSVmulti and CAN Edge. A customer can use the node without a vendor cloud.
3. **On-node baselines with raw clips.** Baseline v2 learns the normal band on the device and sends events with pre- and post-trigger raw data at 10 kHz ([concept, section 5.4](../firmware/sensorknoten-konzept.md#54-event-recording-and-smart-compression)). Only a few premium products do similar work on the device.
4. **Continuous full-rate streaming.** Battery nodes send snapshots; we can stream all three axes continuously over USB for bench setups and training runs. Full rate over Wi-Fi TCP passed one hour on a good link on 2026-12-24, a disturbed link is not tested ([runs](../wifi-tcp.md#stability-at-full-rate)).
5. **USB and Wi-Fi in one node.** LoRa was a third link in the V1 draft. It has a very low priority since 2026-12-21, and Rev A has no module.
6. **Modularity.** The sensor head sits on a cable, and the same carrier can be built for vibration or for a strain-gauge bridge.
7. **ME measuring-amplifier heritage and portfolio.** ME already builds bridge amplifiers with encoder inputs (GSV-6BT) and 19 × 14 mm amplifier boards (GSV-6CPU). That is a credible basis for the load channel.
8. **Low parts cost.** The key parts of the V1 draft cost about US$20–35 (XIAO + LoRa kit and IIS3DWB; the parts of Rev A are not priced), against about €330–470 per sensor for the cheapest published competitors. This compares parts with a selling price: enclosure, assembly, certification and margin are missing on our side.

### 4.2 Gaps against the competition

| Gap | Competitor standard | Our state |
| --- | --- | --- |
| Ingress protection | IP67–IP69K | Not rated, USB-C opening in the wall |
| Temperature | −40 to 85 °C, some to 105–125 °C | 65 °C ambient limit (ESP32-S3R8 with octal PSRAM) |
| Mounting and coupling | Stud on a stainless or aluminium base | External sensor head proposed (metal hex with magnet), not built; mounted frequency response not measured |
| Range and HF channel | 50–80 g, up to 10–20 kHz on one axis | ±16 g, 6 kHz |
| Temperature measurement | Nearly every node | None |
| Battery operation | Integrated, 3–5 years claimed | Rev A has an input for an external battery; not built, life from a model only |
| Commissioning | NFC + app, self-organising mesh | USB shell |
| Certification | CE/RED, often Ex ia | None yet |

## 5. Priorities for V1.1 and V2

Proposals of 2026-12-18. What became of them by 2026-12-22:

| Proposal | State |
| --- | --- |
| 1 Temperature sensor | not on Rev A |
| 2 Speed input | on the Rev A draft for 5 V encoders; 24 V sensors would need another divider; no firmware |
| 3 Load channel | strain-gauge front end on Rev A, as an alternative build to vibration |
| 4 Mechanical coupling | external sensor head [proposed](../../hardware/v1/verification/p4-sensoranschluss.md#externer-sensorkopf-vorschlag-vom-2026-12-22-noch-nicht-entschieden), not decided |
| 5 Sealing | smaller USB opening with a cap, no IP target chosen |
| 6 Battery and interval mode | battery input on Rev A, interval mode [planned](../firmware/intervallbetrieb-und-betriebsarten.md) |
| 7 to 11 | open |

### 5.1 V1.1 (fits the current rework)

1. **Temperature sensor on the vibration board.** Use the spare DF40 contacts for I²C ([D3, D7](../todo/modular-sensor-pcb-v1.1.md#5-progress)). Nearly every competitor reports temperature, and it answers the open 65 °C question (R12).
2. **Make the speed input a headline feature.** Finish D4 for 5–24 V push-pull and open collector. In firmware, add speed-referenced output: order spectrum or bearing defect frequencies at the measured speed. No compact competitor can show this.
3. **Define the load channel.** Choose the J2 front end and check whether an ME amplifier board such as the GSV-6CPU (UART/SPI, 19 × 14 mm) fits the J2 port instead of a new design. This links the node to the GSV portfolio.
4. **Mechanical coupling.** Metal spacers and a stud or bonded metal base at the bearing housing. Measure the frequency response against a reference accelerometer up to 6 kHz ([bring-up step 5](../todo/modular-sensor-pcb.md#draft-release-and-hardware-verification)). Only then publish 6 kHz.
5. **Sealing concept.** Choose a target (IP65 or IP67) and solve the USB-C opening with a sealed connector or a cover.

### 5.2 V2

6. **Integrated battery and interval mode** with a published battery life and its interval assumptions, KPIs over LoRa or BLE and spectra over Wi-Fi only on demand. Target the 3–5 year class at hourly measurements.
7. **Own ESP32-S3 module design** instead of the XIAO, with a part rated to 85 °C or 105 °C. This also frees pins and lets the board shrink.
8. **Optional high-range daughterboard,** for example ±60 g / 8 kHz (ADXL382 class) or an IEPE input for piezo accelerometers, offered through the modular daughterboard.
9. **Commissioning without USB:** BLE provisioning from a phone app, possibly NFC.
10. **Speed fallback:** a magnetometer for motors without an encoder, as ABB, Treon and Augury do.
11. **Certification:** CE/RED first; an Ex variant only if customers ask.

### 5.3 Marketing message

Do not use "smallest measuring amplifier". The replacement proposed on 2026-12-18, "the smallest node we know of that measures 3-axis vibration up to 6 kHz together with shaft speed and load", cannot be used with Rev A either ([section 3.3](#33-verdict)).

What can be said today: an **open data path without a cloud or subscription**, and a **normal band learned on the device with raw data around every event**, shown on the bench. Once the speed input runs, "vibration up to 6 kHz together with a physical speed input in a compact node" can follow, with the survey date and a statement of what the dimensions include.

## 6. Sources

All web sources were accessed on 2026-12-18; the links were not opened again on 2026-12-22.

### Local

- [Enclosure fit](../../hardware/v1/fit.md), [enclosure STEP files](../../hardware/v1/3d/enclosure/), [make_parts.py](../../hardware/v1/3d/make_parts.py), [V1 README](../../hardware/v1/README.md)
- [V1.1 rework plan](../todo/modular-sensor-pcb-v1.1.md), [V1 plan and checklist](../todo/modular-sensor-pcb.md)
- [Sensor node concept](../firmware/sensorknoten-konzept.md), [interval mode](../firmware/intervallbetrieb-und-betriebsarten.md), [power saving](../firmware/energiesparmodus-und-sleep.md)
- [IIS3DWB datasheet](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf)

### Our parts (N)

- N1. CNX Software, XIAO ESP32S3 for Meshtastic & LoRa kit, US$9.90: https://www.cnx-software.com/2024/10/17/xiao-esp32s3-for-meshtastic-lora-devkit-features-wio-sx1262-lora-module/
- N2. DigiKey NL, Seeed 113110064 (s): https://www.digikey.nl/en/products/detail/seeed-technology-co-ltd/113110064/26553901
- N3. ST IIS3DWB product page, budgetary price (s): https://www.st.com/en/mems-and-sensors/iis3dwb.html

### Wireless condition-monitoring nodes (W)

- W1. SKF Enlight Collect IMx-1 data sheet: https://cdn.skfmediahub.skf.com/api/public/0901d19680c211b7/pdf_preview_medium/0901d19680c211b7_pdf_preview_medium.pdf
- W2. SKF Axios data sheet (RS): https://assets.rs-online.com/v1681208578/Datasheets/226c670890448d714bb8172f363f5ddd.pdf
- W3. Octopart, SKF CMWA 6400-5 (s): https://octopart.com/part/skf/CMWA%206400-5
- W4. Schaeffler OPTIME-SET-AW5A-GLB4: https://medias-at.schaeffler.com/en/product/condition-monitoring-solutions/optime/optime-set-aw5a-glb4/p/2442774
- W5. Schaeffler OPTIME product information: https://www.shopibt.com/UserFiles/brands/featured_brands/schaeffler/OPTIME_Condensed.pdf
- W6. ABB Smart Sensor for motors data sheet Rev D: https://library.e.abb.com/public/118675d58b714af7b625711ac289cf53/9AKK10693A9867%20Data%20sheet_ABB%20AbilityTM%20Smart%20Sensor%20for%20motors_EN_RevD_lowres.pdf
- W7. ABB Ability Smart Sensor brochure: https://www.madesmarter.uk/media/fq1lar31/br268-smart-sensor-brochure.pdf
- W8. Siemens SITRANS MS200 / CC220 / SCM IQ: https://cache.industry.siemens.com/dl/files/158/109804158/att_1159413/v1/sitrans_ms200_cc220_scmiq_fi01_en.pdf
- W9. Siemens Industry Mall, 7MP2210-2AB21-2AB1: https://mall.industry.siemens.com/mall/en/WW/Catalog/Product/7MP2210-2AB21-2AB1
- W10. Automation Warehouse, 7MP2210-2AB21-2AB1 (s): https://automation-warehouse.com/products/7mp2210-2ab21-2ab1
- W12. Petasense Vibration Mote Model 4 data sheet: https://manuals.plus/petasense/vibration-mote-wireless-condition-monitoring-sensor-manual.pdf
- W13. Petasense VM4 press release: https://prnewswire.com/news-releases/petasense-unveils-next-generation-vibration-mote-model-4-vm4-revolutionizing-predictive-maintenance-for-critical-machinery-302265817.html
- W14. KCF wireless vibration sensor: http://kcftech.com/solutions/smartsensing-suite/wireless-vibration-sensor/
- W15. Banner Q45VTP/VTPD data sheet: https://info.bannerengineering.com/cs/groups/public/documents/literature/208637.pdf
- W17. Banner QM30VT3: https://www.bannerengineering.com/us/en/products/wireless-sensor-networks/vibration-sensors/qm30vt3.html
- W18. DigiKey QM30VT3-MQP: https://www.digikey.com/en/products/detail/banner-engineering-corporation/QM30VT3-MQP/26766347
- W20. Banner QM30VT3 data sheet (s): https://www.mouser.lt/datasheet/3/5945/1/244688.pdf
- W21. Emerson AMS Wireless Vibration Monitor data sheet: https://www.emerson.com/documents/automation/product-data-sheet-ams-wireless-vibration-monitor-ams-en-7030352.pdf
- W22. Fluke 3563: https://www.fluke.com/en-us/product/condition-monitoring/vibration/3563
- W23. Treon Industrial Node X Ex data sheet: https://treon.fi/wp-content/uploads/2026/05/Datasheet-node-XEx-V1.1-1.pdf
- W24. Treon Industrial Node X: https://kb.treon.fi/products/treon-industrial-node-x/
- W26. Augury Halo R4010 data sheet: https://www.augury.com/wp-content/uploads/2026/11/PB00042-Halo-R4010-Technical-Datasheet.pdf
- W28. Erbessd Phantom Gen 3 data sheet: https://erbessd-instruments.com/wp-content/uploads/2024/07/phantom_g3_datasheet-2.pdf
- W29. Instrumart, Phantom Gen 3: https://www.instrumart.com/products/49700/erbessd-instruments-phantom-gen-3-vibration-sensor

### Wired sensors, reference designs and DAQ (D)

- D1. ifm VVB001 datasheet: https://www.instrumart.com/assets/VVB-1-AXIS-DATASHEET.pdf
- D2. ifm VSE151 datasheet: https://selectumllc.com/attachments/ifm/VSE151-datasheet.pdf
- D3. ifm VSE100 datasheet: https://media.ifm.com/dam/c61f59ef-2381-4b44-8f4c-2cf46dcc999b/Original/VSE100-07_EN-GB.pdf
- D4. ifm VSA001 datasheet: https://media.ifm.com/dam/f4b5f5e9-7e99-460e-8933-bd050953ea7b/Original/VSA001-03_EN-GB.pdf
- D5. ifm edge controller: https://www.ifm.com/gb/en/gb/landingpages/real-time-maintenance/vibration/product-platforms/programmable-edge-controller
- D8. DigiKey VVB001: https://www.digikey.de/en/products/detail/ifm-efector-inc/VVB001/17867043
- D9. DigiKey VSE100: https://www.digikey.de/en/products/detail/ifm-efector-inc/VSE100/17866910
- D10. DigiKey VSA001: https://www.digikey.co.uk/en/products/detail/ifm-efector-inc/VSA001/17866757
- D11. Balluff BCM0001: https://sigma.octopart.com/176346910/instruction_sheet/Balluff-BCM0001.pdf
- D12. RS Ireland BCM0001 (s): https://ie.rs-online.com/web/p/condition-monitoring/2072207
- D13. SICK MPB10 datasheet: https://motionworld.com/assets/SICK-MPB10_VS00VSIQ00-Datasheet.pdf
- D14. RS Austria MPB10 (s): https://at.rs-online.com/web/p/zustandsuberwachung/2754079
- D15. Hansford HS-420: https://hansfordsensors.com/wp-content/uploads/2023/02/HS-420_M12_TS029U.8.pdf
- D16. SKF IMx-8/IMx-16Plus brochure: https://albeco.com.pl/pl/katalog/preview/SKF_Systemy_online_SKF_Multilog_IMx8_IMx16Plus.pdf
- D18. SKF IMx-8/8Plus datasheet: https://cdn.skfmediahub.skf.com/api/public/094952887ee5c656/pdf_preview_medium/094952887ee5c656_pdf_preview_medium.pdf
- D19. ADI ADcmXL3021 (s): https://www.analog.com/en/products/adcmxl3021.html
- D20. DigiKey ADCMXL3021BMLZ: https://www.digikey.de/en/products/detail/analog-devices-inc/ADCMXL3021BMLZ/10124791
- D21. DigiKey article on Voyager4: https://www.digikey.com/en/articles/uncovering-vibration-monitoring-voyager4-essentials-for-practicing-engineers
- D24. DigiKey EV-CBM-VOYAGER4-1Z: https://www.digikey.de/en/products/detail/analog-devices-inc/EV-CBM-VOYAGER4-1Z/25902739
- D29. ST STWIN.box data brief: https://www.st.com/resource/en/data_brief/steval-stwinbx1.pdf
- D31. DigiKey STEVAL-STWINBX1: https://www.digikey.com/en/products/detail/stmicroelectronics/STEVAL-STWINBX1/17879068
- D35. DigiKey IIS3DWBTR (s): https://www.digikey.com/en/products/detail/stmicroelectronics/IIS3DWBTR/11610895
- D36. TI TIDA-01469: https://www.ti.com/tool/TIDA-01469
- D38. MCC 172 electrical specifications: https://assets.testequity.com/te1/Documents/pdf/digilent/Digilent_MCC-172_Electrical-Specifications.pdf
- D39. DigiKey MCC 172: https://www.digikey.com/en/product-highlight/d/digilent/mcc172-iepe-measurement-daq-hat
- D40. Modal Shop 333D01 datasheet: https://www.modalshop.com/docs/themodalshoplibraries/datasheets/333d01-digiducer-industrial-datasheet-ds-0180.pdf
- D41. DigiKey 333D01: https://www.digikey.com/en/products/detail/amphenol-the-modal-shop/333D01/16377480

### Compact measuring amplifiers (A)

- A1. ME GSV-5L: https://www.me-systeme.de/en/pdf/3880/GSV-5L_010-250-2
- A2. ME GSV-1L: https://www.me-systeme.de/en/pdf/2106/GSV-1L_-5+5-250-2
- A3. ME GSV-1M: https://www.me-systeme.de/en/pdf/2112/GSV-1M_010-250-2
- A4. ME GSV-1A: https://www.me-systeme.de/en/pdf/2068/GSV-1A_010-250-2
- A5. ME GSV-6CPU: https://www.me-systeme.de/en/pdf/1628/GSV-6CPU
- A6. ME GSV-6BT: https://me-systeme.de/en/pdf/2884/GSV-6BT
- A7. ME GSV-6K: https://www.me-systeme.de/en/pdf/2121/GSV-6K
- A8. ME GSV-4BT M12: https://me-systeme.de/en/pdf/1170/GSV-4BT_M12
- A9. ME GSV-11H: https://www.me-systeme.de/en/pdf/2128/GSV-11H_010-20-2
- A10. ME GSV-8DS: https://www.me-systeme.de/en/pdf/2513/GSV-8DS_SubD15HD
- A11. ME GSV-2MSD-DI IP65: https://www.me-systeme.de/en/pdf/35144/GSV-2MSD-DI_IP65
- A12. ME GSV-1A4: https://www.me-systeme.de/en/pdf/1100/GSV-1A4_M12-2
- A13. ME GSV-15L (s): https://me-systeme.de/en/pdf/2410/GSV-15L_010-105-3,5
- A14. ME GSV-6L (s): https://me-systeme.de/en/pdf/1629/GSV-6L
- A15. ME GSV-1H (s): https://www.me-systeme.de/en/pdf/2097/GSV-1H_010-250-2
- A16. ME shop, GSV-1A: https://www.me-systeme.de/shop/en/electronics/gsv-1/gsv-1a/gsv-1a
- A17. HBK ClipX: https://www.hbm.com/fileadmin/mediapool/hbmdoc/technical/B04641.pdf
- A18. HBK QuantumX MX1615B: https://www.hbm.com/fileadmin/mediapool/hbmdoc/technical/B03899.pdf
- A19. LORD G-Link-200 user manual: https://physique.ens-lyon.fr/sites/default/files/materiel-physique-notices/N096-091.pdf
- A20. G-Link-200-OEM (s): https://www.microstrain.com/sites/default/files/g-link-200_oem_datasheet_8400-0107_0.pdf
- A21. SG-Link-200-OEM (s): https://www.microstrain.com/sites/default/files/sg-link-200-oem_datasheet_8400-0124_rev_d.pdf
- A22. SG-Link-200 (s): https://www.microstrain.com/sites/default/files/sg-link-200_datasheet_8400-0130.pdf
- A23. Mantracourt DSCUSB: https://scigate.com.sg/images/stories/scigate/products/lcm/dscusbproductsheet.pdf
- A24. Mantracourt ICA: https://www.800loadcel.com/assets/files/electronics/ICA.pdf
- A25. T24 wireless load cell system: https://cdn.shopify.com/s/files/1/0586/3394/5270/files/T24-Wireless-Load-Cell-System-Datasheet.pdf
- A26. Mantracourt T24-SAf (s): https://directindustry.com/prod/mantracourt-electronics-ltd/product-21469-1698510.html
- A27. Interface WTS-AM-1F (s): https://www.interfaceforce.com/products/wireless/transmitters/wts-am-1f-wireless-fast-strain-bridge-transmitter-module/
- A28. FUTEK USB225 datasheet: https://media.futek.com/content/futek/files/pdf/productdrawings/usb225.pdf
- A29. FUTEK USB225 store: https://www.futek.com/store/instruments/usb/high-resolution-load-cell-usb-output-USB225
- A30. FUTEK USB520 (s): https://www.futek.com/store/instruments/usb/mv-v-amplified-and-encoder-input-usb-solution-USB520/FSH03944
- A31. burster 9206 (s): https://pdf.directindustry.com/pdf/burster-measurement-solutions-gmbh/data-sheet-portable-precision-usb-sensor-interface-series-9206/13615-1066356.html
- A32. burster 9235 (s): https://pdf.directindustry.com/pdf/burster-measurement-solutions-gmbh/data-sheet-model-9235/13615-1068722.html
- A33. burster 9250 (s): https://pdf.directindustry.com/pdf/burster-measurement-solutions-gmbh/data-sheet-model-9250/13615-1111966.html
- A34. Kistler 5073B111: https://www.kistler.com/US/en/p/industrial-charge-amplifier-for-multi-purpose-icam-b-5073b111/000000000018047948
- A35. Kistler 5165A (s): https://dmc.dsl.kistler.com/5165A.pdf
- A36. PCB 480C02 (s): https://www.pcb.com/products?m=480c02
- A37. KMT T1-PCM-IND: https://cdn.bestech.com.au/wp-content/uploads/2020/07/T1-PCM-IND-DS.pdf
- A38. KMT TEL1-PCM Flex: https://cdn.bestech.com.au/wp-content/uploads/2020/07/TEL1-PCM-Flex-DS.pdf
- A39. BeanAir AX-3D: https://scigate.com.sg/images/stories/scigate/products/BeanAir/Datasheet-Wireless-Accelerometer-BeanDevice-AX-3D.pdf
- A40. Phidgets DAQ1500: https://www.phidgets.com/?prodid=957
- A41. Loadstar DI-1000: https://loadstarsensors.com/assets/specsheets/di1000.pdf
- A42. PhidgetBridge 1046 (s): https://robotshop.com/products/phidgetbridge-4-input

## 7. Limits of this survey

- Values of competitors come from data sheets, product pages and distributors. No product was tested.
- KCF, Siemens SIMOTICS CONNECT 400, the Banner Q45 dimensions, the STWIN.box dimensions and the Voyager4 IP rating were not published or not reachable.
- Wilcoxon, Waites and Asian OEM nodes were not covered.
- Some volumes rest on an assumed shape (Erbessd, Treon, Augury).
- Prices are snapshots and mostly quantity 1. The big vendors sell hardware with subscriptions, so their per-sensor prices are not comparable with a bare device.
