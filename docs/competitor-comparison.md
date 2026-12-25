# Competitor comparison: what makes the node different

[Project overview](../README.md) · [Detailed competitor analysis](research/competitor-analysis-sensor-node.md) · [Setup panel survey](research/setup-panel-survey.md) · [Fault detection](fault-detection.md) · [Bearing diagnosis](bearing-diagnosis.md) · [Interval energy, explained](firmware/interval-energy-explained.md) · [Carrier Rev A](../hardware/v1/README.md)

> **Status, 2026-12-22.** The products come from a survey of public product pages and datasheets on 2026-12-21, which updates the [analysis of 2026-12-18](research/competitor-analysis-sensor-node.md). The column about our node was checked against `main` and carrier Rev A on 2026-12-22. Our node is a **bench prototype** on ST evaluation boards. The carrier is an engineering draft, and bearing diagnosis, interval mode and battery operation are research or plans.

This page compares the node with eight groups of products for condition monitoring: what we can do today, what is only planned, and where others are ahead. Values of competitors are **what the vendors state**. Nobody here has measured a competitor's product.

**In short:**

- **No single feature is unique.** Several competitors publish the figures of the same sensor chip. Banner learns a baseline on the sensor, ifm and Emerson compute bearing indicators on the device, and wired DIN-rail units track bearing damage frequencies with a speed input.
- **One combination was found nowhere else:** a compact node with a physical speed input that names the damaged bearing part on the device, with an open data path and no subscription. **We do not have it yet either.** The speed input exists on the Rev A draft. The diagnosis runs in the firmware on trial only and was never tried on a damaged bearing there. The method was tested in simulation and on public recordings, not on a machine of our own.
- **Built and already rare:** a band learned per channel on the device, raw data around every event, continuous full-rate streaming over USB, and a documented data path without a vendor cloud. All of it runs on the bench only.
- **The competitors are far ahead on everything that makes a product:** field proof, sealed housings, Ex approvals, published battery life, temperature measurement, commissioning by phone, fleet analytics and service.

![Matrix of criteria against our node and eight product groups. Our node today: built are bandwidth, range, three axes, learned baseline, raw data at events, wireless link, data access without vendor cloud and settings per application. Planned or research are naming the bearing part, the speed input, the load input and battery operation. Missing are temperature, a sealed housing, an Ex approval and field proof.](assets/competitors/matrix.svg)

*Figure 1. The two tables of section 2 at a glance, drawn from their first words by [generate_competitor_figures.py](../scripts/generate_competitor_figures.py). On the website you can pick the criteria you need and see which products remain.*

## 1. How to read this page

| Mark | Meaning for us | Meaning for a competitor |
| --- | --- | --- |
| ✓ **built** | In the firmware, checked on the bench | Stated in the vendor's datasheet or product page |
| **research** | Study or simulation, in the firmware at most as a trial | – |
| **planned** | Concept or board draft, not built | – |
| partly | Only some of the capability, or only in some variants or products of the group | Same |
| ✗ | Not available | Not available, or not published although the datasheet lists comparable features |
| unknown | – | Not found in the public sources |

- Codes such as [S4] point to the [sources](#9-sources), all accessed on 2026-12-21. **(s)** marks a value from a search-engine excerpt of the cited document, because the document itself could not be read. Confirm it before quoting it externally.
- Battery life figures of competitors are **vendor claims** at the vendor's stated interval.
- Prices are distributor list prices at the date of the survey and include different bundles.

**Terms used below:**

- **Band:** the range of normal values the node learns per channel (RMS, peak and kurtosis of each axis). **Stage A** is the current version of this detection; **rule B** is its addition for recurring impacts of varying strength.
- **Envelope** and **order analysis:** methods that make the repeating impacts of a damaged bearing visible. Order analysis uses a speed pulse so that the result does not blur when the speed changes ([bearing diagnosis](bearing-diagnosis.md)).
- **PeakVue Plus** (Emerson) and **BearingScout** (ifm): the vendors' names for their bearing analysis on the device.
- **DIN-rail unit:** condition-monitoring electronics in a control cabinet with wired sensors.

## 2. Comparison table

### 2.1 Measurement and analysis

| Capability | **Us** | SKF Axios, IMx-1 | Schaeffler OPTIME | ABB, Siemens | Emerson AMS Wireless | Banner QM30VT3 | ifm VVB30x | Augury, Petasense | Wired: ifm VSE, SKF IMx-8 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Bandwidth of 5 kHz or more | ✓ **built**: 26.667 kHz, about 6.3 kHz sensor bandwidth; analysed up to 4.5 kHz after resampling to 10 kHz [L1]. The response of a mounted node is not measured | ✓ Axios 26.7 kHz, 6 kHz [S1]; IMx-1 to 10 kHz [S4] | partly: 3 kHz (OPTIME 3) or 5 kHz (OPTIME 5) [S5] | partly: ABB 1.5 kHz, high-performance variant 20 kHz on one axis [S7]; MS200 3.3 kHz [S9] | ✓ 20 kHz on Z at 51.2 kHz sampling, 1 kHz on X/Y [S11] | ✓ 5.3 kHz at 26.8 kHz [S15] | ✓ 2–5600 Hz [S16] | ✓ Augury 8 kHz [S20]; Petasense 6 kHz [S22] | ✓ VSE100 to 12 kHz [S18]; IMx-8 to 40 kHz [S24] |
| Range of 16 g or more | ✓ **built**: ±2 to ±16 g, set by preset [L7] | ✓ Axios 16 g [S1]; IMx-1 50 g [S4] | ✓ ±2–16 g [S5] | ✓ ABB 16 g, 50 g on one axis of the high-performance variant [S7]; MS200 ±4/16 g [S9] | ✓ 80 g on Z [S11] | ✓ ±16 g [S15] | ✓ 16 g [S16] | ✓ Augury ±60 g [S20]; Petasense ±2–16 g [S22] | partly: depends on the connected sensors |
| Three axes | ✓ **built** | ✓ Axios [S1]; IMx-1 not published | ✓ [S5] | ✓ [S7][S9] | ✓ [S11] | ✓ [S14] | ✓ [S16] | ✓ [S20][S22] | partly: 4 or 8 channels for separate sensors [S18][S24] |
| Learns normal behaviour on the device | ✓ **built**, with a known limit: band per channel from 1 s windows, saved in flash [L2]. Accepted with a still sensor; the knock check failed with stage A alone. The fix (rule B, machine preset only) is in the firmware, not yet checked with real impacts [L3] | ✗ on the sensor; machine-learning baseline in the cloud (Axios) [S1] | ✗ on the sensor; machine learning in the cloud [S6] | ✗ on the sensor; analysis on the vendor platform [S7][S9] | unknown | ✓ VIBE-IQ sets baseline and thresholds on the sensor [S14] | partly: limits by ISO 20816-3 machine category, not learned [S16] | partly: Augury auto-baseline within 48 h, split across sensor, gateway and cloud (s) [S21] | unknown |
| Raw data around an event | ✓ **built**: raw clip at 10 kHz around each event, 2–5 s before the trigger by preset, configurable up to 10 s [L2][L7] | partly: IMx-1 measures more often on alarm; waveform weekly [S4] | partly: scheduled waveform once a day [S5] | unknown | partly: scheduled waveforms, 4 per day in the battery figure [S11] | unknown | ✓ up to 12 s of raw data when a limit is exceeded, 9-day value history [S16] | partly: Petasense triggered sequences [S22]; Augury adaptive sampling [S20] | partly: IMx-8 event captures [S24] |
| Names the damaged bearing part | **research**: order analysis with a speed pulse names outer race, inner race, rolling element or cage; tested in simulation, on public lab recordings and with recordings replayed on a shaker; in the firmware as a trial that is off after every start and was tested there only with test pulses [L4] | partly: in the cloud (Axios: ISO zones and machine learning) [S1] | partly: in the cloud; demodulation values on the sensor [S5][S6] | partly: in the cloud: ABB bearing health index [S7] | partly: identifies the shaft speed and correlates measurements to defect types inside the device [S11]; PeakVue Plus separates bearing damage from lubrication (s) [S12]; naming of the bearing part not confirmed | partly: enveloping on the sensor [S14]; naming of the part not found | partly: BearingScout demodulation on the sensor in the DataScience variants VVB302/VVB306 [S16]; naming of the part not found | partly: in the cloud with edge AI (Augury) [S20] | ✓ VSE: amplitudes of configured damage frequencies for inner race, outer race and rolling elements (s) [S19] |
| Physical speed input | **planned**: two-channel pulse input P1 on the Rev A draft, for 5 V encoders with their own supply as drawn; the firmware reads one pulse track for the diagnosis on trial, never tried with a real sensor [L6] | ✗ on the sensor; IMx-1 speed/phase input on the gateway listed as planned [S4] | ✗ [S5] | ✗ no input: ABB derives speed from internal sensors [S8]; MS200 detects on/off only [S9] | ✗ no input: speed from vibration and nameplate data [S11] | ✗ not published | unknown: the speed source of BearingScout is not published | ✗ no input: magnetometer instead (Augury; Petasense VM4 Pro for variable speed) [S20][S22] | ✓ VSE100 two pulse inputs [S18]; IMx-8 two tacho inputs [S24] |
| Load input | **planned**: strain-gauge bridge on the Rev A draft, but as a **second build that replaces the vibration sensor**, not beside it [L6] | ✗ | ✗ | ✗ (ABB estimates power from internal sensors) [S8] | ✗ | ✗ | ✗ | ✗ | partly: VSE100 takes 4–20 mA or 0–10 V instead of a pulse [S18] |
| Temperature | ✗ (none on Rev A) | ✓ [S1] | ✓ [S5] | partly: ✓ MS200 [S9]; ABB unknown | ✓ [S11] | ✓ [S15] | ✓ surface temperature [S16] | ✓ [S20][S22] | unknown |

**Wired DIN-rail systems** (last column) already have what no compact node has: pulse inputs for speed and, on the ifm VSE, bearing damage frequencies for inner race, outer race and rolling elements (s) [S19]. The VSE100 costs about €1,100 before sensors and measures 114 × 50 × 105 mm [S18]. These units sit in a control cabinet and need 24 V or PoE and separate sensors.

<a id="22-power-radio-openness-and-product"></a>

### 2.2 Power, radio, data access and price

| Capability | **Us** | SKF Axios, IMx-1 | Schaeffler OPTIME | ABB, Siemens | Emerson AMS Wireless | Banner QM30VT3 | ifm VVB30x | Augury, Petasense | Wired: ifm VSE, SKF IMx-8 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Runs on a battery | **planned**: battery input on the Rev A draft, interval mode not implemented, nothing measured. Our own figures are in [section 2.3](#23-battery-life-claims-against-our-model) [L9] | ✓ Axios 5 years at one measurement per hour [S1]; IMx-1 4–8 years at overall values every 8 h and a weekly waveform [S4] | ✓ up to 5 years [S5] | ✓ ABB up to 5 years (AA), up to 15 years (high performance, C cell) [S7]; MS200 2–5 years [S9]; SC400 up to 2 years at a 5 min interval and one upload per day (s) [S10] | ✓ 3–5 years at 13 values per hour and 4 waveforms per day [S11] | partly: the sensor is wired; Q45 battery radio node more than 24 months [S13] | ✗ wired | ✓ Augury 3–5 years [S20]; Petasense 1–2 years at 8 measurements per day (pre-release sheet) [S22] | ✗ 24 V or PoE [S18][S24] |
| Wireless link | ✓ **built**: Wi-Fi with TCP, beside USB-C; full rate over TCP passed one hour on a good link, a disturbed link is not tested [L10]. No LoRa module on Rev A; BLE in hardware, unused | ✓ BLE 5 to gateway (Axios) [S1]; 2.4 GHz mesh (IMx-1) [S4] | ✓ Wirepas mesh [S5] | ✓ BLE (ABB, MS200) [S7][S9]; Wi-Fi (SC400) (s) [S10] | ✓ WirelessHART [S11] | partly: the sensor has Modbus RS-485 and IO-Link; Q45 radio 900 MHz or 2.4 GHz [S13][S14] | ✗ IO-Link, wired [S16] | ✓ BLE and NFC to gateway (Augury) [S20]; Wi-Fi (Petasense) [S22] | ✗ Ethernet [S18][S24] |
| Data access without vendor cloud | ✓ **built**: documented binary frames over USB and TCP, shell, Python recorder and verifier, browser live view; no cloud, no subscription [L10]. But it is our own format, not a fieldbus standard, and TCP has no encryption or authentication | ✗ Axios is sold with a 5-year cloud subscription [S2] | ✗ vendor app and cloud [S6] | ✗ vendor platforms; SC400 works only with SIDRIVE IQ Fleet (s) [S10] | ✓ WirelessHART is an open standard [S11] | ✓ Modbus and IO-Link [S14] | ✓ IO-Link to PLC and IT at the same time; ifm's moneo software optional [S16] | ✗ service platforms [S20][S22] | ✓ Ethernet with TCP/IP (VSE100) [S18]; Modbus (IMx-8) [S24] |
| Settings per application | ✓ **built**: presets for machines and three rail positions, every trigger setting through the shell [L7]. Rail thresholds are not yet based on vehicle recordings | unknown | unknown | unknown | unknown | unknown | partly: ISO 20816-3 machine category [S16] | unknown | unknown |
| Sealed housing, IP65 or better | ✗ no IP rating: case with a USB opening and cable grommets, not tested; ambient limit 65 °C from the ESP32-S3 module with PSRAM [L12] | ✓ Axios IP69 [S1]; IMx-1 IP69K [S4] | ✓ IP69K [S5] | ✓ ABB IP66/67 [S7]; MS200 IP69 [S9]; SC400 IP65 from version FS03 (s) [S10] | ✓ IP66 [S11] | partly: Q45 radio node IP67 [S13]; the sensor's rating is not in our sources, −40 to 105 °C [S15] | ✓ IP67/68/69K [S16] | ✓ Augury IP66/68/69K [S20]; Petasense IP67 [S22] | ✗ cabinet unit, VSE100 IP20 [S18] |
| Approval for explosive areas | ✗ | partly: IMx-1 zone approval listed as applied for [S4] | unknown | partly: ABB Ex ia [S7]; Siemens unknown | ✓ Ex ia [S11] | unknown | unknown | partly: Petasense Class I Div 2 [S22]; Augury unknown | unknown |
| Product on sale | ✗ bench prototype on ST evaluation boards; the carrier is not manufactured; no machine measured | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Price | not set; key parts of the V1 draft (XIAO with LoRa kit, IIS3DWB) about US$20–35 [L11]; the parts of Rev A are not priced | Axios 5-pack €1,757 with a 5-year cloud subscription (VAT not stated) [S2] or €1,825 excl. VAT [S3]; gateway €325–415 extra [S3] | not published | not published | not published | US$325 (wired QM30VT3-MQP) [S15] | VVB30x not found; VVB001 (1 axis) €464 net [S17] | not published | VSE100 about €1,100 before sensors [S18]; IMx-8 not published |

Further products in the [detailed analysis](research/competitor-analysis-sensor-node.md#2-competitor-survey) fill the same pattern: the Erbessd Phantom Gen 3 is the smallest wireless node found (about 40 cm³, from US$399.95 [S23]), KCF sells a wireless sensor with up to 5 years at 10 min [S25], and the wired SICK MPB10 keeps a teach-in reference and raw data on an IO-Link sensor, the same idea as ifm's. Treon, Fluke and Balluff add nothing that changes the comparison.

### 2.3 Battery life: claims against our model

A battery life means little without its interval. The figure puts each claim next to its interval, where our survey has one, and adds the values of our model.

![Battery life in years. Vendor claims: SKF Axios 5 at one measurement per hour, SKF IMx-1 4 to 8 at overall values every 8 h, Schaeffler OPTIME up to 5, ABB up to 5 and up to 15, Siemens MS200 2 to 5, SC400 up to 2 at 5 min, Emerson 3 to 5 at 13 values per hour, Banner Q45 more than 2, Augury 3 to 5, Petasense 1 to 2 at 8 per day, KCF up to 5 at 10 min. Our model on 7 Ah: today's firmware 0.3 at 10 min, tuned Wi-Fi every 6th cycle 0.8 to 0.9 at 10 min, tuned Wi-Fi 1.7 to 2.4 at 1 h.](assets/competitors/battery-claims.svg)

*Figure 2. Blue: vendor claims, not verified. Orange: our [energy model](firmware/interval-energy-budget.md), not measured, for a node that does not exist yet. The orange ranges span the two self-discharge assumptions; the supply of Rev A would take another 8 % at 10 min and 12 % at 1 h from the upper ends.*

- **At 10 min we would be behind most vendors**, even after all planned firmware work: 0.8 to 0.9 years against 2 to 5 years. KCF claims up to 5 years at 10 min [S25].
- **At 1 h the model reaches the lower end of the field**, 1.7 to 2.4 years with a Wi-Fi connection in every cycle.
- **The comparison is not like for like.** Our cycle records 10.65 s on three axes at the full rate and evaluates it on the node. Most vendors send a few values per measurement and a waveform once a day or less. Several use primary lithium cells; our model has a rechargeable 7 Ah cell.

<a id="23-new-since-the-analysis-of-2026-12-18"></a>

### 2.4 New since the analysis of 2026-12-18

- **ifm VVB30x** (VVB301/302/305/306): a 3-axis IO-Link sensor with ISO 20816-3 limits, an unbalance detector, BearingScout demodulation in the DataScience variants, a 12 s raw-data buffer on limit violations and a 9-day history [S16]. The earlier analysis listed only the 1-axis VVB001. This is the closest wired competitor to our on-device approach.
- **Siemens SIMOTICS CONNECT 400**: battery and Wi-Fi, up to 2 years at a 5 min interval, IP65 from version FS03, and it works only with SIDRIVE IQ Fleet (all (s)) [S10].
- **SKF Axios price**: distributors list the 5-pack at €1,757 including a 5-year cloud subscription [S2] and at €1,825 excluding VAT [S3], about €350–365 per sensor and higher than the ≈US$1,250 per 5-pack in the earlier analysis.
- **ifm VSE**: its manual describes per-part bearing damage frequencies (s) [S19], so speed-referenced bearing diagnosis exists today in wired DIN-rail electronics.

## 3. Where we sit

![Grid of analysis on the device against data access. Names the bearing part from a speed input: only the wired ifm VSE and our unbuilt target. Learned baseline or bearing indicators on the device: Augury with a cloud; our node today, Banner, Emerson and ifm VVB30x without one. Diagnosis elsewhere: SKF Axios, Schaeffler, ABB, Siemens and Petasense, all with a cloud.](assets/competitors/positioning.svg)

*Figure 3. Positioning by the author, a judgement derived from the rows "Learns normal behaviour", "Names the damaged bearing part", "Physical speed input" and "Data access without vendor cloud". The top-right cell holds only a wired DIN-rail unit and our unbuilt target. The figure says nothing about robustness, battery or field proof, where we are behind.*

<a id="4-where-we-are-better"></a>

## 4. Where we are better, or could be

| Strength | State | Why it matters |
| --- | --- | --- |
| **Open data path, no subscription** | ✓ built | Raw data, statistics, spectra and events reach any PC over USB or TCP without a vendor cloud. The CAN Edge input for the node is still an open pull request. Most wireless competitors are sold with their cloud. |
| **Learned band plus raw clips around every event** | ✓ built (bench) | The node learns what is normal for this machine and sends the 10 kHz raw data before and after each event ([event detection](firmware/ereigniserkennung.md)). Recurring knocks of varying strength are a known limit of stage A; rule B is built against them, but not yet checked with real impacts. Among the products surveyed, Banner (VIBE-IQ) and the wired SICK MPB10 (teach-in) learn on the sensor, Augury partly with its gateway and cloud; ifm keeps 12 s of raw data but uses fixed ISO limits. |
| **Continuous full-rate streaming** | ✓ built over USB | All three axes continuously for bench setups and training runs. Over Wi-Fi TCP a one-hour full-rate run passed on a good link on 2026-12-24, a disturbed link is not tested ([Wi-Fi and TCP](wifi-tcp.md#stability-at-full-rate)). Battery nodes send snapshots. |
| **Transparent figures** | ✓ built | Reference models replay every device decision from a recording (`events.py`), and the studies publish their failures and limits, for example the [knock check that failed](firmware/baseline-v2-design.md#known-limit-recurring-impacts-of-varying-strength). We found no false-alarm figures published by the vendors. |
| **Settings per application** | ✓ built | Presets for machines and rail positions. The impact rule is configurable per preset ([decision](firmware/impact-threshold-study.md#decision-needed)). |
| **Speed input on a compact node** | **planned** (Rev A draft; the firmware reads pulses only for the diagnosis on trial) | Bearing lines at the measured speed. Compact competitors estimate speed from a magnetometer or nameplate at best; physical speed inputs exist only in DIN-rail units of 600–716 cm³ ([analysis, section 2.4](research/competitor-analysis-sensor-node.md#24-what-the-survey-shows)). |
| **Names the bearing part on the node** | **research**, on trial in the firmware | We found no compact node that names the part from a speed pulse. On public lab recordings the result depends on the data set. Paderborn (CC BY-NC): outer race 79 of 80, inner race 74 of 80. Ottawa: inner race 12 of 12, outer race 0 of 12. UORED: its inner race count is no evidence, because only 1 of 10 remains once the wrong file speeds are repaired. **Healthy bearings raised false calls in every data set** (up to 19 of 20), and ball and cage faults were mostly missed ([results](bearing-diagnosis.md#34-real-damaged-bearings-four-public-data-sets)). |
| **Load on the node** | **planned, not beside vibration** | Rev A takes a strain-gauge bridge *instead of* the vibration sensor. A baseline per load state, which needs both at once, is not possible with this board. |
| **Parts cost** | estimate | Key parts of the V1 draft (XIAO with LoRa kit, IIS3DWB) about US$20–35, against about €330–470 per sensor for the cheapest competitors with published prices (SICK, Banner, SKF Axios, Erbessd, ifm, Balluff); KCF offers a US$199 trial program [S25]. This compares **parts with a selling price**: the converter, memory, switches and M8 cable of Rev A, board, enclosure, cable, battery, assembly, certification and margin are missing on our side. |

## 5. Where others are better

| Gap | Competitor standard | Our state |
| --- | --- | --- |
| **Field proof and installed base** | Products on sale for years, with case studies and service | Bench only. The diagnosis is tested on public lab recordings (races found in some data sets, healthy bearings often flagged), on [nine pulp mill machines](research/factory-bearing-data.md) and with recordings [replayed on a shaker](diagnostics/shaker-results.md), not with our own sensor on a machine ([how sure](bearing-diagnosis.md#38-how-sure-can-we-be)) |
| **Battery life, published** | 2–5 years typical, up to 8 or 15 years, most with their interval | No battery operation yet. A model gives 0.8 to 0.9 years at 10 min after all planned work ([what it needs](firmware/interval-energy-explained.md#4-what-a-year-of-battery-life-needs)) |
| **Ruggedness and approvals** | IP67–IP69K, −40 to 85 °C, Ex ia at ABB, Emerson and Treon; stud mounting on a metal base | No IP rating, USB opening in the case, 65 °C ambient limit, plastic case, mounted response not measured. An external sensor head is [proposed](../hardware/v1/verification/p4-sensoranschluss.md), not built ([analysis, section 4.2](research/competitor-analysis-sensor-node.md#42-gaps-against-the-competition)) |
| **Temperature** | Almost every node | None |
| **Range and high-frequency channel** | Emerson 80 g and 20 kHz, SKF IMx-1 50 g and 10 kHz, ABB 50 g and 20 kHz on one axis | ±16 g and about 6 kHz; early bearing faults that ring at 10–30 kHz are out of reach; axle box shocks exceed the range ([deployment profiles](firmware/einsatzprofile.md)) |
| **Commissioning** | Phone app with NFC or BLE, self-organising mesh | USB shell; Wi-Fi credentials typed in a terminal |
| **Cloud analytics, fleet view and expert service** | Dashboards, fleet comparison, analyst reports (SKF, Augury, Schaeffler) | The CAN Edge gateway stores and shows data in InfluxDB and Grafana, but its input for our node is still an open pull request ([backlog](../TODO.md)); no fleet analytics, no analysts |
| **Industrial interfaces** | IO-Link, Modbus, WirelessHART | Own frame format; no fieldbus, no encryption on TCP |
| **Support and supply** | Global sales and service organisations | Project team |

## 6. What we should learn from them

1. **Publish battery life with its interval**, as every vendor does ("5 years at one measurement per hour"), and only after the [measurement protocol](firmware/interval-energy-budget.md#6-measurement-protocol) has replaced the model with a current trace.
2. **Start from a standard band before learning** (ifm): ISO 20816-3 machine categories give a sensible alarm on day one, while the learned band needs an hour or more.
3. **Keep a short history on the node** (ifm's 9-day value history): a technician can see the last days without a gateway.
4. **Separate lubrication from bearing damage** (Emerson PeakVue Plus): a lubrication warning is cheap to act on and should not wait for the order analysis.
5. **Say when the first verdict comes** (Augury: within 48 h): our learning time per preset should be stated the same way.
6. **Add temperature and a magnetometer** for speed when no encoder is fitted (ABB, Augury, Petasense); the analysis already proposes both ([priorities](research/competitor-analysis-sensor-node.md#5-priorities-for-v11-and-v2)).
7. **Commission from a phone** over BLE, and seal the housing to at least IP67 before field tests.
8. **Offer an open standard next to our format,** for example Modbus or MQTT on the gateway, so customers without CAN Edge can connect.

## 7. Open questions

- **Is SKF Axios being discontinued?** Several RS Components listings were reported as discontinued in a search excerpt; the RS page itself refused access.
- **How does ifm BearingScout get the speed, and does it name the part?** Check the VVB302 operating instructions and IO-Link description.
- **Siemens SIMOTICS CONNECT 400 vibration specification** (bandwidth, range, sampling): the datasheet was too large to read here.
- **Banner QM30VT3 raw data**: whether the sensor can send waveforms on an event.
- **Does any compact wireless node have a physical speed input?** Not found among the products surveyed. Wilcoxon, Waites, Hansford wireless and Asian OEM nodes were not covered ([analysis, section 7](research/competitor-analysis-sensor-node.md#7-limits-of-this-survey)).
- **Our claims that need a measurement:** detection rates on a test rig with seeded faults, the historical data from Herr Kabelitz, the battery current, and the frequency response of the mounted node.
- **Price:** our product price, including enclosure, battery variant, certification and support, is not set, so the parts cost comparison is not a price comparison.

## 8. Related pages

- [Competitor analysis](research/competitor-analysis-sensor-node.md): about 50 products with dimensions, the size claim and the V1.1/V2 priorities
- [Fault detection](fault-detection.md): how the node detects faults
- [Bearing diagnosis at a glance](bearing-diagnosis.md) and [interval mode](firmware/intervallbetrieb-und-betriebsarten.md): the target application
- [Detection architecture](firmware/detection-architecture.md): what runs on the node, the gateway and the server

## 9. Sources

All web sources were accessed on 2026-12-21; the links were not opened again on 2026-12-22. **(s)** = value from a search-engine excerpt of the cited document.

### Our node (L)

- L1. [Smart sensor node concept, signal chain](firmware/sensorknoten-konzept.md#4-signal-chain-26667-khz-to-10-khz) and [IIS3DWB datasheet](referenz/pdf/ST_IIS3DWB_Datenblatt.pdf)
- L2. [Event detection](firmware/ereigniserkennung.md) and [baseline v2 stages](firmware/baseline-v2-design.md#9-stages-and-acceptance)
- L3. [Impact threshold study, decision](firmware/impact-threshold-study.md#decision-needed). [Rule B in the firmware](firmware/impact-rule-firmware.md), board check of 2026-12-19 without a vibration source
- L4. [Bearing diagnosis at a glance](bearing-diagnosis.md), [order analysis design note](firmware/order-analysis-design.md), [bearing core in the firmware](firmware/bearing-core.md) and [shaker results](diagnostics/shaker-results.md)
- L6. [Carrier Rev A, connectors](../hardware/v1/README.md#connectors) and [circuit review](../hardware/v1/verification/README.md#circuit-review-of-2026-12-22) (speed divider), [interval mode, requirements](firmware/intervallbetrieb-und-betriebsarten.md#1-requirements)
- L7. [Deployment profiles, presets](firmware/einsatzprofile.md#1-presets)
- L9. [Interval energy budget](firmware/interval-energy-budget.md) and [explanation](firmware/interval-energy-explained.md), a model without measurements
- L10. [USB interfaces](usb-schnittstellen.md) and [Wi-Fi and TCP](wifi-tcp.md)
- L11. [Analysis, differentiators](research/competitor-analysis-sensor-node.md#41-differentiators-to-build-on)
- L12. [Analysis, our node](research/competitor-analysis-sensor-node.md#1-our-node) and [enclosure fit](../hardware/v1/fit.md#usb-c-access)

### Competitors (S)

- S1. SKF Axios data sheet (RS): https://assets.rs-online.com/v1681208578/Datasheets/226c670890448d714bb8172f363f5ddd.pdf
- S2. Acorn Industrial, SKF CMWA 6400-5, 5-pack including 5-year cloud subscription, €1,756.65: https://acorn-ind.co.uk/p/cmwa6400-5-skf
- S3. ERIKS NL, Axios Wireless Sensor 5 Pack, €1,825.00 excl. VAT; Wi-Fi gateway €325, Ethernet gateway €415: https://shop.eriks.nl/en/axios-wireless-sensor-cmwa-pr1579278074600255/0
- S4. SKF Enlight Collect IMx-1 data sheet: https://cdn.skfmediahub.skf.com/api/public/0901d19680c211b7/pdf_preview_medium/0901d19680c211b7_pdf_preview_medium.pdf
- S5. Schaeffler OPTIME product information: https://www.shopibt.com/UserFiles/brands/featured_brands/schaeffler/OPTIME_Condensed.pdf and https://medias-at.schaeffler.com/en/product/condition-monitoring-solutions/optime/optime-set-aw5a-glb4/p/2442774
- S6. Schaeffler OPTIME brochure: https://www.schaeffler.com/remotemedien/media/_shared_media/08_media_library/01_publications/schaeffler_2/brochure/downloads_1/opt_de_en.pdf
- S7. ABB Ability Smart Sensor brochure: https://www.madesmarter.uk/media/fq1lar31/br268-smart-sensor-brochure.pdf
- S8. ABB Smart Sensor for motors data sheet Rev D: https://library.e.abb.com/public/118675d58b714af7b625711ac289cf53/9AKK10693A9867%20Data%20sheet_ABB%20AbilityTM%20Smart%20Sensor%20for%20motors_EN_RevD_lowres.pdf
- S9. Siemens SITRANS MS200 / CC220 / SCM IQ: https://cache.industry.siemens.com/dl/files/158/109804158/att_1159413/v1/sitrans_ms200_cc220_scmiq_fi01_en.pdf
- S10. Siemens SIMOTICS CONNECT 400 data sheet (s): https://assets.new.siemens.com/siemens/assets/api/uuid:36e91c37-de7a-4af1-8997-54d07ce8b748/dimc-b10048-00-7600dbsimoticsconnect400-en-300.pdf
- S11. Emerson AMS Wireless Vibration Monitor data sheet: https://www.emerson.com/documents/automation/product-data-sheet-ams-wireless-vibration-monitor-ams-en-7030352.pdf
- S12. Emerson, Using PeakVue Plus technology for detecting anti-friction bearing faults (s): https://www.emersonautomationexperts.com/wp-content/uploads/2021/04/Using-PeakVue-Plus-Technology-for-Detecting-Anti-Friction-Bearing-Faults.pdf
- S13. Banner Q45VTP/VTPD data sheet: https://info.bannerengineering.com/cs/groups/public/documents/literature/208637.pdf
- S14. Banner QM30VT3 product page: https://www.bannerengineering.com/us/en/products/wireless-sensor-networks/vibration-sensors/qm30vt3.html
- S15. Banner QM30VT3 data sheet (s): https://www.mouser.lt/datasheet/3/5945/1/244688.pdf and DigiKey QM30VT3-MQP: https://www.digikey.com/en/products/detail/banner-engineering-corporation/QM30VT3-MQP/26766347
- S16. ifm VVB30x factsheet, 11.2024: https://media.ifm.com/CIP/mediadelivery/asset/4ca636328f70fc47a989f012c029c89f/Factsheet_VVB301_ENGB_112024_low.pdf
- S17. DigiKey ifm VVB001: https://www.digikey.de/en/products/detail/ifm-efector-inc/VVB001/17867043
- S18. ifm VSE100 datasheet: https://media.ifm.com/dam/c61f59ef-2381-4b44-8f4c-2cf46dcc999b/Original/VSE100-07_EN-GB.pdf and DigiKey VSE100: https://www.digikey.de/en/products/detail/ifm-efector-inc/VSE100/17866910
- S19. ifm efector800 VSE001 manual, function section (s): https://manualslib.fr/manual/322348/Ifm-Efector800-Vse001.html?page=18
- S20. Augury Halo R4010 data sheet: https://www.augury.com/wp-content/uploads/2026/11/PB00042-Halo-R4010-Technical-Datasheet.pdf
- S21. Augury press release, Halo R4000 edge AI platform (s): https://www.businesswire.com/news/home/20241112051493/en
- S22. Petasense Vibration Mote Model 4 data sheet: https://manuals.plus/petasense/vibration-mote-wireless-condition-monitoring-sensor-manual.pdf
- S23. Erbessd Phantom Gen 3 data sheet: https://erbessd-instruments.com/wp-content/uploads/2024/07/phantom_g3_datasheet-2.pdf and Instrumart: https://www.instrumart.com/products/49700/erbessd-instruments-phantom-gen-3-vibration-sensor
- S24. SKF IMx-8/IMx-8Plus data sheet: https://cdn.skfmediahub.skf.com/api/public/094952887ee5c656/pdf_preview_medium/094952887ee5c656_pdf_preview_medium.pdf
- S25. KCF wireless vibration sensor: http://kcftech.com/solutions/smartsensing-suite/wireless-vibration-sensor/
