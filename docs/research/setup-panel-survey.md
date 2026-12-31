# Survey: how competitors build setup and monitoring panels

[Project overview](../../README.md) · [Competitor comparison](../competitor-comparison.md) · [Detailed competitor analysis](competitor-analysis-sensor-node.md)

> **Status, 2026-12-21.** Read-only web research done in an unattended run, before the remaining work on the setup page (`tools/xyz-setup.html`, branch `feature/xyz-setup`). Requested by Herr Kabelitz on 2026-12-18. Nobody installed or used any of the products. The findings come from vendor web pages, manuals mirrored on ManualsLib, app store pages and search excerpts. Many vendor manuals are only available as PDFs, and the research did not download files, so several points rest on search excerpts and are marked **(s)**. The page takes about 15 minutes.

**In short:**

- **The competitors make commissioning short by asking for little.** The installer taps the phone on the sensor (NFC) or pairs it over Bluetooth, names the position, picks a machine class, and the product does the rest. SKF Axios lets the user change neither the interval nor the alarm levels [W1].
- **Almost everyone combines a learned baseline with a fixed limit from a standard.** The fixed limit comes from the ISO 10816/20816 machine class (SICK, SKF Axios, Schaeffler OPTIME, Amazon Monitron, ifm) and applies while the baseline is still learning [W1][W5][W12][B5].
- **Three things were rare or missing in the sources this search read, and our page can do them better:** showing learning progress (found only at Banner, as a register count, from a search excerpt (s) [B8]), checking the installation with a test measurement (found only in ifm's assistant, a "test sensor signals" step [B2]) and explaining each setting with its effect.
- **Measuring amplifier software contributes the safety around writing settings.** ME's GSVmulti colours buttons that write device memory yellow and asks for confirmation [A1]. HBK ClipX reports when the original settings of the active parameter set are no longer in use and advises saving them (m) [A4]. Dewesoft users lost calibration changes because the large **OK** button did not save the sensor (s) [A10].
- **Proposed plan:** finish the browser check, then add a guided first-time flow, separate status lights for node health and machine state, and the learning progress to the page. After that comes applying from the page (P3) with a "modified" indicator and profile files, then the on-site test with a test knock (P4). Firmware additions follow only with the owner's decision: ISO limit, run gate, identify LED. See [section 5](#5-proposed-plan-for-the-remaining-setup-page-work).

## 1. Question and method

**Question (Herr Kabelitz, 2026-12-18):** how do competitors build their setup and monitoring panels and tools? What should we adopt, do similarly, not do and do better before the setup page is finished?

**Method.** Three research subagents searched the web in parallel, one per group:

1. Wireless condition monitoring nodes and their apps.
2. Wired sensors, IO-Link and diagnostic electronics with their parameter software.
3. Compact measuring amplifiers and data acquisition software, with ME's GSV software as the internal reference.

An independent reviewer on a different model then fetched the HTML sources without the (s) label and checked the claims against them. No claim was contradicted. Claims the reviewer did not find on the cited page were corrected, narrowed or removed: details of the SICK MPB10 limits and alarms, ClipX user levels and help, the Treon speed guidance and the scope of an owner decision.

**Labels used in the tables:**

| Label | Meaning |
| --- | --- |
| no label | read on the vendor's own HTML page or app store page |
| (m) | read in a copy of the vendor manual on ManualsLib or a similar site |
| (c) | marketing claim of the vendor, not checked |
| (s) | only from a search excerpt; the page or PDF was not opened |

**Not covered:** burster and Kistler software, Siemens SIDRIVE IQ in detail, any hands-on use. **User complaints:** the app store pages had almost no reviews (two ratings for SKF Axios and Schaeffler OPTIME each), and no forum threads were found except for Dewesoft.

## 2. Our setup page today

The page, its description `docs/xyz-setup.md` and its validation page `docs/validation/xyz-setup.md` existed only on `feature/xyz-setup` when this survey was written (2026-12-21). *Since merged:* the [page](../xyz-setup.md) and its [validation](../validation/xyz-setup.md) are part of this repository. The page is an offline browser page that talks to the node's shell port over USB (Web Serial).

- **State row:** sensor, capture, data quality, monitoring and last event. A list **What to look at** names every problem in one sentence, most important first.
- **Five stations along the signal:** Measure, Learn, Trigger, Record, Send. Each has a picture and its settings. Every setting has an info card: what it is, what a higher and a lower value does, allowed values and the node's key.
- **Planning:** changes are blue until they reach the node. **Review changes** lists each change, when it applies and what follows from it, then the node validates the values. Today the user copies shell commands and pastes them into a terminal. `apply` from the page is plan item P3.
- **Preview:** a claimed USB preview shows RMS, learning phase, events, raw counts and frame gaps. The browser check with a person at the port chooser is still open.
- **Presets** per application (machine, rail), and the node reports learning phase and learned windows in `setup status`.

## 3. What the competitors do

### 3.1 Wireless condition monitoring nodes

| Product | Commissioning | Settings the user sees | Monitoring view | Help |
| --- | --- | --- | --- | --- |
| SKF Axios [W1][W2] | App on a phone that must be online; NFC tap from a brochure (s). Asset name (max 60 characters), asset class, sensor position | Interval fixed at 1/h, Fmax fixed at 6 kHz; alarms from ISO 20816-1 by asset class plus a learned baseline after **2–3 weeks**; alarm levels not settable. Warnings and alarms count only measurements above 0.5 mm/s ("on" measurements) | Velocity RMS and temperature; 3-axis plots and battery status added in later app versions. Asset is Healthy or Maintenance; acknowledging sets Maintenance | Feedback per alert ("No failure detected", "Undetermined"). SKF states that Axios detects anomalies but does not diagnose faults |
| SKF Enlight Collect IMx-1 [W3] | Small Manager app over BLE; activate the sensor only at its mounting position (s) | Expert settings in @ptitude Observer on the PC; all alarms off by default (s) | Analysis in the desktop software (s) | not found |
| Schaeffler OPTIME [W4][W5] | Screw or glue, NFC activation, name the point, answer machine questions such as rigid or elastic mounting (s). Manual has chapters for moving and replacing a sensor (s) | Learning mode sets the alarm thresholds from activation on (s). A case study shows limits learned on a machine that already had an unbalance (s) | Traffic light with several warning stages, machines sorted by criticality, trends, raw data, maintenance notes | "Likely causes of potential machine defects" |
| ABB Ability Smart Sensor [W6] | App, register, activate, "Commission new asset", choose an equipment profile, enter motor nameplate data (s) | not found | One traffic light per fault type (vibration, bearing, misalignment, rotor winding), rolled up into one condition per motor (s) | Colour meanings in words (s) |
| Siemens SITRANS MS200 [W7] | BLE, battery, "quick commissioning" (c) | Data cycle from 1/100 s to 1/24 h; battery life "depends on measurement settings" | Anomaly detection and e-mail notification in the SITRANS SCM IQ web app | Tutorial videos |
| Treon Industrial Node X [W8][W9] | not found | **Most configurable:** measurement profiles from timers, measurement sets and calculations; editable interval, axis, samples, range, filters, wake-up threshold | Device view with connection, uptime, battery (s) | Plain guidance by speed: the defaults suit machines above 600 rpm; for 120–600 rpm and below 120 rpm it names other timers and measurement sets (FFT every 12 h or 24 h). Disable unused measurements to save battery |
| Augury Halo [W10][W11] | Separate installation app, trained installers; map the sensor to machine and **bearing**; app validates the radio signal (better than −75 dBm) (s) | Done by Augury's service | Four states (Acceptable, Monitor, Alarm, Danger); separate **IoT health** view for the devices | Prescriptive diagnostics, analysts on call |
| Amazon Monitron [W12][W13] (no longer open to new customers; included for its detailed public documentation) | Wizard in three steps: gateway, asset, sensors. Machine class from ISO 20816, position type that cannot be changed after pairing. "The machine must be in a healthy state before you pair" | ML baseline plus ISO 20816 limits | Healthy, Warning, Alarm, Maintenance, No sensor; charts with ISO warning and alarm lines (seen only in image descriptions); each alert says whether ISO or ML and vibration or temperature raised it | A plain recommendation per state; closing an alert asks for failure mode, cause and action. ISO alerts can be muted while ML alerts continue |

### 3.2 Wired sensors, IO-Link and diagnostic electronics

| Product | Commissioning | Settings | Monitoring | Help |
| --- | --- | --- | --- | --- |
| ifm VVB001 / VVB01x, moneo [B1][B2][B3][B4] | Either the universal VVB001 with IO-Link parameters, or a preset variant chosen by machine size and speed (above 600 rpm or 120–600 rpm). Mounting guidance. For the VSE electronics the assistant runs: load parameter set → **test sensor signals** → limits and alarm behaviour → service file | Switch points with ISO 10816 limits; moneo wizards for limits and raw data (s); SmartLimitWatcher learns limits with a teach phase and sensitivity presets inactive/low/medium/high/custom, separated by operating state (s) | Indicators named by fault: impact (a-peak), fatigue (v-RMS), friction (a-RMS), temperature. Tickets on ISO limits, rules can be paused for maintenance (s) | Wizards |
| SICK MPB10 [B5][B6] | Power, factory settings, configure via SOPAS or IO-Link, data after about 250 ms (m) | a-RMS and v-RMS have a **yellow pre-limit and a red maximum**; the other time features (variance, kurtosis, crest factor and others) have min/max limits (m). **ISO 10816-3 mode:** one index selects machine group and foundation and fills in the zone borders, for example group 1 rigid 2.3 / 4.5 / 7.1 mm/s (m) | Current zone as a value ("2 = Zone B") (m) | not checked |
| Banner QM30VT with VIBE-IQ [B7][B8] | Snap Signal software on Windows over USB to RS-485 (s), IO-Link | VIBE-IQ learns warning and alarm thresholds; about **300 samples** to learn (m). **Run gate:** readings below an "ON" threshold are discarded (m, manual of the QM30VT2 variant). FMax options show resolution against measurement time (s) | **Learning progress as samples remaining** in a register (s); re-learning by command, thresholds frozen until then (s) | Video |
| Emerson AMS Wireless Vibration Monitor [B9][B10] | Configure before mounting (s); **Guided Setup or Manual Setup** (s) | Up to 13 values with 3 alerts each (s); default analysis bands; collection on schedule, on alarm or on demand, explained as a battery trade-off. Rough starting limits as multiples of today's level: 2× (at least 0.05 in/s), 4×, 8×; the manual does not recommend them as a programme (m) | Six levels that separate **sensor and data problems** (Saturated, Sensor, Range) from machine alarms (Advisory, Maintenance, Failed) (m) | Analyst service |
| SKF Multilog IMx with @ptitude Observer [B11][B12] | Wizards for machines and points; copy a configured machine as a template; change many points at once (s) | Alarm library, speed-dependent adaptive alarms (s) | Tree with alarm status on every node, alarm list with acknowledgement, plain-text diagnoses (s) | not found |
| Balluff BCM0001 with CMTK [B13] | Dashboard built automatically from the connected sensors (s) | Limits with warning output (s) | Grafana dashboards, alert indicator app | not found |

### 3.3 Measuring amplifiers and data acquisition software

| Tool | Writing settings | Grouping and help | Live view | Files and profiles |
| --- | --- | --- | --- | --- |
| ME GSVmulti [A1][A2] | **Buttons that change device memory are yellow** (since v1.41); saving to device storage asks for confirmation (since v2.03) | Menus; free-text units; a warning at measurement start when data rate² × interval × channels exceeds 20 million | Online monitor with value and Yt displays, live spectrum; triggers on threshold, timer or input with pre- and post-trigger values (PRO) | Session files, Save/Load Settings, **Help → Create Settings Archive** (a ZIP of all settings without measurements) |
| HBK ClipX [A3][A4][A5] | Browser interface in the device. A message reports when the original settings of the active parameter set are no longer in use and advises saving (m). Assistant that measures two load points (m) | User management (m); details not checked | Start screen with values, peaks, limit switches; invalid data shows **INVALID** (m). **Identify button** makes the device LED flash (m) | Parameter sets switchable in under 100 ms, backup and restore, **device cloning** (m). Known limits: one Ethernet client at a time; Ethernet access cannot be protected by password or HTTPS (m) |
| HBK catman Easy/AP [A6] | Automatic device scan; TEDS options | Channel table with selectable columns; plain rules in the FAQ, for example no zero balance while a job runs | **Live values in the channel list** to check that channels work | Project files; a user layer of the sensor database that updates do not overwrite |
| HBK MicroStrain SensorConnect [A7] | **Idle mode for configuration**, settings applied explicitly (m); settings kept in non-volatile memory (s) | not found | Dashboards with time series, text and gauge widgets; confirmations in green, items needing attention in orange (m) | not found |
| DewesoftX [A8][A9][A10] | Sensor editor; channel setup preview at reduced rate (s) | not found (manual blocked) | Overload indicator widget (s) | Setup files; **Save revision asks for a short note** (s). Complaint: calibration lost after **OK** instead of **Save sensor** (s) |

## 4. Assessment

### 4.1 Adopt

| # | What | Seen at | Why it fits us | Where |
| --- | --- | --- | --- | --- |
| A1 | **Node health separate from machine state.** Own badges for sensor, data path (saturation, gaps, losses) and connection, apart from the monitoring state | Emerson [B10], Augury [W11], ClipX INVALID [A4], Monitron "No sensor" [W13] | `setup status` already reports errors, losses and frame gaps. Mixing them with events lets a data fault look like a machine fault | Page only |
| A2 | **Mark actions that write to the node and confirm them.** One colour for "writes to the node", a confirmation that names the node and the changes, and a **modified** indicator while the node runs values that are not saved | GSVmulti [A1], ClipX message about changed parameter sets (m) [A4] | Fits P3. The blue "planned" colour stays; writing needs its own colour and words | P3 |
| A3 | **Profile files, backup and a support archive.** Export the active profile, import it as a draft, and a support file with settings, firmware and status but no device ID or Wi-Fi data | GSVmulti archive [A1], ClipX cloning [A5], catman [A6], Dewesoft revisions [A9] | Already planned in P3. The support archive is new and helps remote support | P3 |
| A4 | **Explain each alert with its source.** Which trigger (RMS, peak, kurtosis, rule B, drop), which axis, against which band, and whether the band was learned or restored | Monitron [W13], OPTIME [W5], SKF diagnoses [B12] | The node already sends the trigger reason; the page should say it in words | Page only |
| A5 | **"Learn only on a healthy machine."** Ask the installer to confirm a healthy, representative run before learning, and say what happens otherwise | Monitron [W12], OPTIME case [W5] | Our learned band would also accept a fault as normal. Matches step 5 "Einmessen" of the setup plan | Page only |
| A6 | **Learning progress in time.** Show learned windows, the remaining time and what is learned, not only the phase | Banner (samples remaining, (s)) [B8] | The status has the phase and learned windows; the remaining time follows from `monitor.learn_s` | Page only |

### 4.2 Do similarly, adapted to our node

| # | What | Seen at | Our version |
| --- | --- | --- | --- |
| S1 | **Guided setup next to the full view** | Emerson Guided/Manual Setup [B9], Monitron wizard [W12], ifm assistant [B2] | A short first-time flow over the stations: connect → check signal → choose preset → learn → test knock → hand over. The stations stay as the expert view |
| S2 | **Presets by machine class and speed** | ifm variants by speed [B1], Treon speed groups [W8], SKF Axios and Monitron asset classes [W1][W12] | Keep our presets per application, and name for each preset the machines and speed range it suits. No new firmware |
| S3 | **Fixed standard limit as a floor under the learned band** | SICK ISO mode [B5], SKF Axios [W1], Monitron [W13], ifm [B3] | Needs velocity RMS in the monitoring. Since this survey the cycle result has it (10 to 1000 Hz, [cycle.cpp](../../main/cycle.cpp)), the 1 s windows and the learned band do not. Proposal for the owner, not part of the page work. It would give an alarm during learning and on a machine learned with a fault |
| S4 | **Run gate for learning** | Banner ON threshold [B7], SKF Axios 0.5 mm/s [W1], ifm operating states [B3] | A standstill would not dilute the band. Firmware change; proposal for the owner. Related to the load-cycle notes in `TODO.md` |
| S5 | **Trade-off shown at the setting** | Treon and Siemens battery [W8][W7], Emerson interval [B9], Banner FMax vs time [B7] | Our info cards already say what higher and lower values do. Once interval mode exists, add battery days and data volume per year from the energy model |
| S6 | **Identify the node** | ClipX LED [A4] | A shell command that blinks an LED on the node, so the right node is picked when several are connected. Whether the carrier has a usable LED is not checked. Small firmware change; proposal |
| S7 | **Commissioning from a phone** | SKF, Schaeffler, ABB, Monitron (NFC or BLE) [W1][W4][W6][W12] | Already a known gap in the [competitor comparison](../competitor-comparison.md). Web Bluetooth or the Wi-Fi channel (plan item T2) could carry the same page later. Owner decision |

### 4.3 Do not do

| What | Seen at | Why not |
| --- | --- | --- |
| Hide interval and alarm levels from everyone | SKF Axios [W1] | The owner decided on 2026-12-18 that the impact rule and its parameters stay configurable per preset, and the node is meant for bench and field use with different needs. Keep the expert view closed by default instead |
| Diagnosis only in a vendor cloud, account or online phone required | SKF Axios [W1], ABB subscription after 2 months (s) [W6] | The node evaluates locally (architecture decision of 2026-12-21). The page works offline |
| Network access without protection | ClipX: Ethernet access cannot be protected by password or HTTPS (m) [A5] | The Wi-Fi control channel (T2) needs pairing and protection before it writes settings |
| A commit button that looks final but does not save | Dewesoft OK vs Save sensor (s) [A10] | One clear write action with its own words; leaving the page with planned changes warns |
| All alarms off and thresholds at zero after commissioning | SKF IMx-1 (s) [W3] | A node that is commissioned must monitor something. Our presets start with active triggers |

### 4.4 Do better

| What | Gap at the competitors | Our way |
| --- | --- | --- |
| **Installation check with a test knock** | In this search only ifm's assistant tests the sensor signal [B2]; Augury checks the radio signal (s) [W10]. None of the sources read shows a test measurement through to a recorded event | P4: a knock at the mounting point must reach Trigger and Record; the page shows the clip, the trigger reason and that Send delivered it |
| **Explain every setting with a picture** | In the sources read, help is mostly manuals, videos or short texts | Keep the station pictures and info cards; add the consequence of planned values, as today |
| **Show learning, band and trigger together** | Most sources read say nothing about learning progress; Banner shows a count (s) | Learn and Trigger pictures with the real band, once the node reports it (today they are sketches) |
| **Separate planned, active and saved values** | ClipX reports changed parameter sets (m); the other sources read show no such distinction | Planned (blue), active and saved values side by side, with when a change applies |
| **Open data path** | Most products need the vendor's gateway and cloud | Keep the documented frames and shell commands visible on the page |

## 5. Proposed plan for the remaining setup page work

The order keeps each step useful on its own and puts page-only work before firmware changes. It does not change the plan items of the setup plan `docs/superpowers/plans/2026-12-16-xyz-setup-und-fehlererkennung.md` on `feature/xyz-setup` (the copy beside this survey was older then); it adds to them. The support archive in step 3 is new; the rest of step 3 is P3 as planned.

| Step | Content | Needs | Check |
| --- | --- | --- | --- |
| 0 | Finish the open checks first: browser check of the preview with a person at the port chooser, F4 event during Wi-Fi link loss | Person at the board | [Validation page](../validation/xyz-setup.md) |
| 1 | **Done on 2026-12-22, checked with the simulated node.** Page only (no firmware): A1 node health badges, A4 alert explained in words, A6 learning progress with remaining time, A5 "healthy run" confirmation before learning, S2 preset descriptions by machine and speed | Status fields that exist today | Node tests with the simulated node; browser check |
| 2 | **Page part done on 2026-12-22, board run open.** Guided first-time flow (S1) over the stations, ending with a hand-over summary | Step 1 | Simulated node, then one board run |
| 3 | **Applying is done on 2026-12-29** ([check](../validation/xyz-setup.md#writing-settings-from-the-page)), with a provisional yellow. [Profile files](../xyz-setup.md#profile-files), [presets](../xyz-setup.md#presets) and the [support file](../xyz-setup.md#support-file) as well. **P3 apply from the page** with A2 write colour, confirmation and modified indicator; A3 profile export and import and the support archive (no device ID, no Wi-Fi data) | P3 as planned | P3 tests and verification as planned |
| 4 | **P4 on-site test** with the test knock (section 4.4) and the troubleshooting steps | P3 | Board run with a person and a knock source |
| 5 | **Firmware proposals, only with the owner's decision:** S3 ISO limit (velocity RMS), S4 run gate, S6 identify LED, S5 battery and data volume at the setting once interval mode exists | Owner decision | Host tests, board run |
| 6 | **Later:** S7 phone or Wi-Fi commissioning (T2), access protection for writing over Wi-Fi | T2 | As planned in T2 |

## 6. Open questions for the owner

1. Should the node get a fixed ISO 10816/20816 velocity limit under the learned band (S3)? It needs velocity RMS in the monitoring, not only in the cycle result, and a machine class per node.
2. Should learning ignore standstill (S4 run gate), and which signal decides "running": RMS above a threshold, or the speed input of the V1 carrier?
3. Is commissioning from a phone a goal for the product (S7)? If yes: Web Bluetooth with the same page, or an app?
4. Which colour and words should mark "writes to the node", in line with GSVmulti's yellow?

## 7. Sources

All pages were read on 2026-12-21. Labels as in [section 1](#1-question-and-method).

**Wireless nodes**

- [W1] SKF Axios technical FAQ: https://skftechnicalsupport.zendesk.com/hc/en-us/articles/8104349791891-SKF-Axios-Technical-FAQ
- [W2] SKF Axios app store page: https://apps.apple.com/us/app/skf-axios/id1659834627?l=en
- [W3] SKF IMx-1 manual (s): https://www.manualslib.com/manual/2518683/Skf-Imx-1.html
- [W4] Schaeffler OPTIME manual (PDF, s): https://www.schaeffler.com/remotemedien/media/_shared_media/08_media_library/01_publications/schaeffler_2/manualmountingoperation/downloads_7/optime_manual_de_de.pdf
- [W5] Schaeffler OPTIME app store page: https://apps.apple.com/us/app/id1485357824 · customer case (PDF, s): https://www.schaeffler.com/remotemedien/media/_shared_media/08_media_library/01_publications/schaeffler_2/global_technology_solution/downloads_28/customer_success_story_0159_de_en.pdf
- [W6] ABB Ability Smart Sensor user guide (PDF, s): https://library.e.abb.com/public/80d80b6b23ba49dda329b62a82f2fd46/9AKK107045A8954_ABB%20Ability%20SmartSensor_user%20guide_RevF.pdf
- [W7] Siemens SITRANS condition monitoring: https://www.siemens.com/en-us/products/sitrans/condition-monitoring/
- [W8] Treon Industrial Node X configuration: https://kb.treon.fi/products/treon-industrial-node-x/configuration/
- [W9] Treon Connect events (s): https://kb.treon.fi/treonconnect/events/qstech_2eventsweb/
- [W10] Augury Halo installation app (s): https://endpoint.augury.com/en/articles/11990272-an-overview-of-the-halo-installation-app
- [W11] Augury app store page: https://apps.apple.com/us/app/augury-app/id6578444113
- [W12] Amazon Monitron getting started, step 2: https://docs.aws.amazon.com/Monitron/latest/getting-started-guide/step-2.html
- [W13] Amazon Monitron getting started, step 3: https://docs.aws.amazon.com/Monitron/latest/getting-started-guide/step-3.html

**Wired sensors and diagnostic electronics**

- [B1] ifm VVB start page: https://www.ifm.com/au/en/shared/products/condition-monitoring/vvb/start-your-vibration-analysis
- [B2] ifm VSE/VSA integration: https://www.ifm.com/de/de/shared/technologien/from-vibration-to-real-time-maintenance/vse-vsa-integration
- [B3] ifm IO-Link vibration monitoring: https://www.ifm.com/de/en/shared/technologies/real-time-maintenance/product-platform/io-link-vibration-monitoring · SmartLimitWatcher (s): https://ifm.com/us/en/shared/industry-4-0-moneo/products/smartlimitwatcher
- [B4] ifm moneo vibration add-on (s): https://www.ifm.com/nz/en/product/QMR050
- [B5] SICK MPB10 manual, ISO mode (m): https://www.manualslib.com/manual/2897361/Sick-Mpb10.html?page=33 · limits: https://www.manualslib.com/manual/2897361/Sick-Mpb10.html?page=32
- [B6] SICK MPB10 manual, parameter groups (m): https://www.manualslib.com/manual/2897361/Sick-Mpb10.html?page=27
- [B7] Banner VIBE-IQ manual (m): https://www.manualslib.com/manual/3236448/Banner-Amg.html?page=13 · QM30VT3: https://www.bannerengineering.com/my/en/products/wireless-sensor-networks/vibration-sensors/qm30vt3.html
- [B8] Banner VIBE-IQ registers (PDF, s): https://info.bannerengineering.com/cs/groups/public/documents/literature/b_51937365.pdf
- [B9] Emerson AMS Wireless Vibration Monitor (bands, collection modes): https://www.emerson.com/en/automation-systems/asset-performance-management/machinery-health-management/AMS-Wireless-Vibration-Monitor · user guide (PDF, s): https://d1-auth.emerson.com/documents/automation/manuals-guides-ams-wireless-vibration-monitor-user-guide-ams-en-7073636.pdf
- [B10] Emerson AMS manual, status levels and starting limits (m): https://www.manualslib.com/manual/2151198/Emerson-Ams.html?page=22
- [B11] SKF Analyst point setup (wizard and template claims rest on search excerpts (s)): https://skftechnicalsupport.zendesk.com/hc/en-us/articles/360033177614
- [B12] SKF @ptitude Observer release (s): https://reliabilityweb.com/news/article/upgrade_to_skf_ptitude_observer_condition_monitoring_software_released
- [B13] Balluff Condition Monitoring Toolkit (s): https://www.balluff.com/en-nl/software-and-system-solutions/condition-monitoring-toolkit

**Measuring amplifiers and data acquisition software**

- [A1] ME GSVmulti change history: https://www.me-systeme.de/produkte/software/gsvmulti/anleitungen/gsvmulti_en.txt
- [A2] ME GSVmulti product page: https://me-systeme.de/en/software/gsvmulti
- [A3] HBK ClipX manual, assistant (m): https://www.manualslib.de/manual/768339/Hbm-Clipx.html?page=87 · https://www.manualslib.de/manual/768339/Hbm-Clipx.html?page=88
- [A4] HBK ClipX manual, start screen and identify (m): https://www.manualslib.de/manual/768339/Hbm-Clipx.html?page=86 · parameter sets: https://www.manualslib.de/manual/768339/Hbm-Clipx.html?page=107
- [A5] HBK ClipX manual (other edition), Ethernet access (m): https://www.manualslib.de/manual/951529/Hbm-Clipx.html?page=105
- [A6] HBK catman FAQ, DAQ project setup: https://www.hbm.com/en/9820/catman-faqs-setup-daq-project/
- [A7] MicroStrain SensorConnect quick start guide (m): https://manualzilla.com/doc/5933626/sensorconnect
- [A8] Dewesoft channel setup (s): https://manual.dewesoft.com/x/setupmodule/general/analog/channelsetup/sensorssettings
- [A9] Dewesoft overload indicator (s): https://manual.dewesoft.com/x/measure/displaydesign/viscontrol/overloadindicator
- [A10] Dewesoft forum, lost calibration (s): https://forum.dewesoft.com/software-discussions/dewesoft-software/lose-calibration-when-editing-sensors-in-dewesoft-x1
