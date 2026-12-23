# XYZ setup and local fault detection: implementation plan of 2026-12-16

[Event detection](../../firmware/ereigniserkennung.md) · [USB interfaces](../../usb-schnittstellen.md) · [Wi-Fi and TCP](../../wifi-tcp.md) · [CAN Edge integration plan of 2026-12-04](2026-12-04-sensor-node-latency-and-can-edge.md) · [Live view](../../live-view.md)

<a id="xyz-setup-und-lokale-fehlererkennung--umsetzungsplan"></a>

**Status 2026-12-22:** archived plan. No task is complete in `main`. Large parts of the setup work exist on a branch, see [What became of it](#what-became-of-it-2026-12-22).

> [!NOTE] Archive
> This is a plan of 2026-12-16, translated from German on 2026-12-22 and kept for its reasoning. It does not describe the present firmware: `main` has none of the setup service, no setup page and none of the detectors D2 to D4. For the current facts, read [event detection](../../firmware/ereigniserkennung.md), the [shell commands](../../usb-schnittstellen.md#shell-commands), the [saved settings](../../firmware/einsatzprofile.md#3-saved-settings-and-band), the [Wi-Fi and TCP behaviour](../../wifi-tcp.md) and [how fault detection works](../../fault-detection.md).

**Goal.** An installer can set up and check an ESP with its own sensor on site, over USB or Wi-Fi, and transfer its settings to further matching devices. The ESP monitors the machine on its own. CAN Edge adds independent measurements to the finding.

**Architecture.** The firmware owns the binding settings and checks changes from the panel and the shell in the same way. The second panel uses the measurement display of XYZ Live and holds changes as a draft until they are confirmed. In autonomous operation the measurement runs independently of preview and gateway.

**Technology.** XIAO ESP32-S3, IIS3DWB, ESP-IDF 6.0.2, C++, the existing XYZ frames, HTML/JavaScript, a local Python tool for the Wi-Fi setup, CAN Edge on the Raspberry Pi.

**Basis.** State of 2026-12-16, firmware `main` at `612d729`. The requirements come from a local collection of ideas (not in the repository) and are included here for readers of the online repository. The [detection architecture](../../firmware/detection-architecture.md), the [event model](../../firmware/ereigniserkennung.md) and the [earlier integration plan](2026-12-04-sensor-node-latency-and-can-edge.md) give the technical context. New file names, formats, transport paths and acceptance values are design decisions. The project files for the implementation are created only in the respective tasks.

## What became of it (2026-12-22)

The state comes from the Git history of 2026-12-22. "On a branch" means that the work is not in `main`; none of these branches will be merged before January 2027. An integration branch (commit `d66c8af`) already combines `feature/xyz-setup` with other open branches.

The checkboxes below are those of the original plan. They stay open because no item is complete in `main`. The copy of this plan on `feature/xyz-setup` ticks the items done there. The checks are recorded in `docs/validation/xyz-setup.md` on that branch.

| Task | State | Evidence | Note |
| --- | --- | --- | --- |
| M0 Baseline | On a branch, partly open | `feature/xyz-setup`: `5112828`, `8b46ded`, `8926a17`; `tests/fixtures/xyz_setup/` | Baseline, recordings and reference calculations are there. Mounting, power supply and a recording with real rhythm events are missing |
| T1 Control and preview | On a branch, partly open | `feature/xyz-setup`: `6383c15`, `6a8bacd`, `834aeb4`, `2c97c7a`; `docs/xyz-setup-protocol.md` | JSON protocol, USB adapter and simulated adapter work. The adapter does not send long requests yet. The extra actions for acquisition, reference and network do not exist |
| T2 Wi-Fi control channel | Open, superseded in part | No branch contains `main/setup_server.cpp` or `scripts/xyz_setup_bridge.py` | The decision of 2026-12-21 plans a return channel over Wi-Fi for configuration, approvals and firmware updates ([backlog](../../../TODO.md)). A page served by the node is [under consideration](../../firmware/intervallbetrieb-und-betriebsarten.md#9-web-interface-from-the-node-consideration) |
| F1 Shared device state | On a branch, checked on the board | `feature/xyz-setup`: `6383c15`; `main/setup_service.cpp` | `describe`, `read` and `status` |
| F2 One check for all writes | On a branch, checked on the board | `feature/xyz-setup`: `0203e07`; `main/setup_validation.cpp` | `validate`, the shell and the data port use the same rules |
| F3 Atomic profiles | On a branch, checked on the board | `feature/xyz-setup`: `8411af4`, `92c1cf8`; `main/settings_slots.cpp` | Two storage slots with revisions, and `apply`. A cut in the middle of a flash write is covered only by the host test |
| F4 Preview and autonomous capture | On a branch, partly open | `feature/xyz-setup`: `00e62e7`, `708fb1b`, `f314e02`; `main/acquisition.cpp` | Checked on the board, including the saved autonomous start. An event during a lost Wi-Fi link is untested |
| P1 Connect and preview | On a branch, partly open | `feature/xyz-setup`: `ea60cdd`, `22759d1`, `2c97c7a`; `tools/xyz-setup.html` | USB only. The manual browser check of the preview is open. The page shows values, not yet time plots and spectra |
| P2 Fields and help | On a branch, partly open | `feature/xyz-setup`: `22759d1`; `tools/xyz-setup-model.js` | Fields and limits come from the device, with info cards. Suggestions from a test run, site data and bearing data are missing |
| P3 Profile transfer | Open, groundwork on a branch | `feature/xyz-setup`: `22759d1` (page), `92c1cf8` (`apply`) | The page plans and validates changes, then gives out shell commands. It does not send `apply` and has no profile files |
| P4 Conflicts and on-site check | Open, groundwork on a branch | `feature/xyz-setup`: `22759d1`; `research/setup-panel-survey`: `ffb952f` | The page explains some conflicts, such as a post-trigger longer than the event limit. Rule fixture, test clip check and acceptance report are missing. The survey of competitor panels proposes the next steps |
| D1 Feature contract | Open, superseded in part | No branch contains `main/detection.hpp`; draft cycle result on a branch (commit `3cdabb0`) | In interval mode the cycle result becomes the [common contract](../../firmware/intervallbetrieb-und-betriebsarten.md) for learning, trends and gateway |
| D2 Fixed health reference | On a branch, not integrated | `feature/xyz-setup`: `f47bac1`, `3ebf584`; prototype `research/stage-c-prototype`: `5d3e0c3` | The C++ module matches the prototype in host tests. It is not connected to monitoring, shell or storage |
| D3 Bands and control clips | Bands on a branch, control clips open | `feature/xyz-setup`: `a820abb`, `9368625`; prototype `research/band-energy-shadow`: `984759e` | Twelve band values as a build option, checked on the board, not used for detection. Interval mode plans [reduced control clips](../../firmware/intervallbetrieb-und-betriebsarten.md#6-data-tiers-and-transmission) |
| D4 Envelope | On a branch, not integrated; superseded in part | `feature/xyz-setup`: `af07b51`, `51c4616`; `main/envelope.cpp` | Compiled, but not fed with captures. [Order analysis](../../firmware/order-analysis-design.md) now covers bearing faults; its C++ core is on `feature/bearing-core` (`2745a7a`) |
| D5 Comparison on CAN Edge | Open, superseded in part | Protocol and reader on `feature/can-edge-protocol`: `6821020` | On 2026-12-21 the project chose local evaluation on the node; CAN Edge does remote monitoring and long-term evaluation ([review](../../research/detection-architecture-review.md#6-recommended-decision)). The [read-only ESP input](2026-12-04-sensor-node-latency-and-can-edge.md#upstream-review-2026-12-16) was not merged on 2026-12-16 |
| A1 Two devices | Open | No record in `main` or on a branch | Needs a second board, T2 and P3 |
| A2 Resources | Open | Single measurements only: [Wi-Fi runs](../../wifi-tcp.md#stability-at-full-rate) in `main`, band values and F4 memory on `feature/xyz-setup` | `docs/validation/xyz-resources.md` does not exist. Current at the supply input is not measured |
| A3 Benefit and approval | Open | No branch contains `scripts/research/evaluate_xyz_setup.py` | Separate studies are in `main`: [impact threshold](../../firmware/impact-threshold-study.md) and [real damaged bearings](../../research/real-bearing-data.md). They do not replace the comparison planned here |

**Later decisions that change the plan:**

- **Interval mode (2026-12-18).** The target application measures at intervals and sleeps in between. Continuous measurement stays for bench setups and training runs. [Interval mode](../../firmware/intervallbetrieb-und-betriebsarten.md)
- **Speed and load on the node.** The plan sends external speed and load only to CAN Edge. The interval mode concept gives the node its own [speed, load and torque input](../../firmware/intervallbetrieb-und-betriebsarten.md#1-requirements).
- **Local evaluation with remote maintenance (2026-12-21).** The node evaluates everything itself. A return channel for configuration, approvals and updates over the air is planned, not implemented. [Backlog](../../../TODO.md)

<a id="übergreifende-anforderungen"></a>

## General requirements

- **One local measurement source per ESP.** In today's setup these are the three axes of the IIS3DWB. Externally measured speed, load, temperature or position go only to CAN Edge. A new sensor type can later be the local source of another node.
- **Keep the origin visible.** "Automatic from the ESP" applies to the device's own information, direct measurements and clearly labelled estimates from the local signal. Defaults, file values, catalogue data, entries by the installer and measurements from CAN Edge get their own origin labels.
- **Two equal ways to operate.** The new panel and the shell use the same device functions. Help texts and soft warnings belong in the panel. Binding limits and the check for simultaneous changes are in the device.
- **Connection, data preview and monitoring have separate states.**
  - Connecting and reading the status start no measurement stream.
  - The preview requires a choice of mode and a start.
  - Once activated, autonomous operation measures even when the user interface is closed.
  - Existing recording tools keep their present start path in classic operation.
- **Compatibility.** The existing XYZ Live, old recordings, saved settings, the USB shell, present TCP clients and GSVmulti stay part of the regression. New diagnoses run in observation mode first. A changed warning rule may change the present alarm behaviour only after a traceable approval.

<a id="reihenfolge-und-arbeitsteilung"></a>

## Order and division of work

The chapters are ordered by responsibility. This table defines what is implemented first and when something is approved.

| Step | Tasks and dependencies | Proof at completion |
| --- | --- | --- |
| 0 · Secure the baseline | M0. Bring forward the contract and example data from T1, run the Wi-Fi resource test from T2 early | Reproducible comparison runs, the same device contract for everyone involved |
| 1 · Read only | F1, USB part of T1, skeleton of P1 with a simulated device. In parallel D1 with existing test recordings | Identical status in panel and shell, zero unintended streams or writes |
| 2 · Set up over USB | F2 → F3 → F4, complete T1, P1 → P2 → P3, today's rules from P4 | A1 with two devices and USB, existing events unchanged in D1, first intermediate product usable on site |
| 3 · Wi-Fi and autonomous operation | Integrate T2 with F4, repeat A1 over Wi-Fi. In parallel D2 based on D1 and F3 | Both ways set up the same device. A lost connection does not interrupt local monitoring in A2 |
| 4 · Wear and early damage | Measure D2 and D3 separately, then check them together. Build D4 on the checked signal path. Extend P2 and P4 with each new capability | Comparison of time features, drift, band energy and envelope in A3. Functions can be switched off one by one |
| 5 · CAN Edge and pilot | D5 can start with test data once the finding format of D1 exists. Repeat A1 to A3 with the finished combination | Approval matrix per sensor type, mounting, operating range, way of operation and diagnosis method, with open restrictions |

**Distribution during implementation.**

- The firmware area covers F1 to F4 and the integration of T1/T2 on the device.
- The panel area covers the bridge, the browser adapter and P1 to P4.
- The diagnosis area delivers D1 to D5 with reference data and separate changes in the gateway repository.
- For shared files, one responsible person integrates the changes one after the other.
- The coordination decides on protocol changes, disputed measurement findings and approvals.
- Hardware runs on the same board take place one after the other.

<a id="m0--ausgangsstand-und-testmaterial-sichern"></a>

### M0: Secure the baseline and test material

- [ ] Record the baseline in `docs/validation/xyz-setup.md`.
  - Contents: the states of both repositories, build variants, board, sensor, mounting, power supply, network conditions, active preset and learning state.
  - Start with the existing checks from A3.
  - Log faults that already exist in the baseline separately.
- [ ] Secure reference recordings with `scripts/capture_xyz.py` or from existing recordings.
  - One short recording each for monitoring, full rate, a normal event and a rhythm case.
  - Add an interruption and a restart within the same boot.
  - For each case, store expected values, origin, usage rights, checksum and the way to reproduce it under `tests/fixtures/xyz_setup/`.
  - Keep large or confidential measurement series local and supply a small reproducible substitute for the automatic tests.
- [ ] Record the example data from both research branches with commit ID and generator script.
  - Take the reference calculations over into the implementation branch or add them as versioned inputs and outputs.
  - The later tests must work without checked-out research branches.
  - Commit the comparison log and the approved test data together.

<a id="was-heute-begrenzt-ist"></a>

### What is limited today (state of 2026-12-16)

All values in this table are the state of 2026-12-16. Checked on 2026-12-22: the firmware in `main` has not changed since `612d729`, so the limits and sizes still apply. The memory, load and Wi-Fi figures are measurements of 2026-12-16; the learning history size is a model value.

| Quantity | Baseline | Consequence for the panel and the tests |
| --- | --- | --- |
| Learning and memory | Learning time 30 s to 7 days, at least 30 learned windows. Sliding horizon 60 s to 24 h. Both 1 h by default | Show progress in valid windows and the actual readiness. A fixed band also uses at most 86,400 values per channel. For a longer learning time, explain which part enters the calculation |
| Signal analysis | Native about 26.67 kHz, processed 10 kHz, FFT with 4,096 points, line spacing about 2.44 Hz | Show fixed values. Treat the output interval of 0 to 3,600 s separately from the FFT size and the analysis needed internally. 0 switches the spectrum output off |
| Event | Pre-trigger 0–10 s, post-trigger 1–60 quiet one-second windows, event limit 1–600 s | The limit bounds the duration. Reading the whole clip from the ring at the end does not work for long events. Send it continuously during the event |
| Memory | About 397 KiB for nine hybrid learning histories according to the model. Separate XYZ ring with 262,144 records of 6 bytes, 1.5 MiB for about 26 s at 10 kHz | Budget every new feature group separately. For the trend, first use a fixed reference and running sums. Plan another 24 h history per feature only after a measurement |
| Whole system with Wi-Fi at full rate | In the comparison run 166 KiB of internal heap free, largest block 124 KiB, 5,074 KiB of PSRAM free, core 1 at 22.8 % load | The shares of the individual detectors and the reserves during a TLS connection setup still have to be measured |
| Transmission | 87 aborted captures in 1 h at an average of 156.5 KiB/s over TCP. Earlier settings also had aborts | Gap-free full rate over Wi-Fi is not accepted yet. Measure local acquisition, monitoring and preview separately |

Sources in the project are the [limit check and band calculation](../../../main/monitor.cpp), the [signal path](../../../main/processing.hpp), the [learning history](../../research/compact-learned-set.md), the [resource measurements](../../firmware/optimierungen.md) and the [long Wi-Fi test](../../wifi-tcp.md#stability-at-full-rate).

<a id="prüfschwerpunkte"></a>

## Main points to test

| Fault situation | Expected behaviour | Responsibility |
| --- | --- | --- |
| Wrong device, or a shell setting changed since the last read | Applying stops before writing and shows the new state | Firmware, profile import, acceptance A1 |
| Connection or power fails while saving | After reading again, a complete old or new revision is visible. Nothing is executed twice | Firmware, transport, A1 |
| The receiver stalls, restarts or is already occupied by CAN Edge | Local monitoring stays active, conflicts and gaps become visible | Firmware, transport, A2 |
| Healthy load changes, a change of mounting or a learning run on an already damaged machine | No silent approval as a new healthy reference | Panel, detectors, A3 |
| Weak recurring damage without a time trigger, missing speed or clipped peaks | Control clips and quality information stay available, a cause is stated only with sufficient evidence | Detectors, CAN Edge, A3 |

<a id="zielbild-für-den-monteur"></a>

## Target workflow for the installer

1. **Connect.** Choose USB or Wi-Fi, compare device and mounting point, check the sensor state and the active profile version. If monitoring is running, confirm that this is the right node.
2. **Prepare the configuration.** Export an existing profile from the device as a file, open another profile file as a draft or start with a suitable preset. View the changes and their effects on the reference.
3. **Check.** Start the measurement preview deliberately, check signal quality, measuring range and actual thresholds. A preview of the draft uses replay or simulated data and carries its own label. A real preview shows the device configuration that is active at that moment.
4. **Apply.** Check target device, changes and warnings, confirm, read the result again. Trigger a required measurement restart deliberately. Show accepted parameters and effects still pending separately.
5. **Calibrate on the machine.** Record representative healthy operation including transitions. Check and approve the reference, replay a test case and check the finding. Log missing operating states as pending. A checked signal path, an approved reference and a proven detection benefit are three different results.
6. **Hand over.** Activate the chosen operating mode, check the restart, export profile and acceptance report locally. After a problem, load an earlier complete configuration as a new, checked draft. After a new installation, assess the reference again.

<a id="entscheidungen-an-den-schnittstellen"></a>

## Decisions at the interfaces

<a id="bedienung-über-usb-und-wlan"></a>

### Operation over USB and Wi-Fi

A normal browser cannot use the existing raw TCP port directly like a measurement client. In addition, port 5001 today starts the capture on connection and discards incoming commands. For Wi-Fi, a local bridge on the setup computer is therefore planned. It serves the second page with its local resources and translates between the browser and a separate, protected TCP setup channel of the ESP. This works in the local network without a running CAN Edge. For USB, the page uses the serial ports chosen by the user, like XYZ Live. [Browser limits with TCP](https://developer.chrome.com/docs/iwa/direct-sockets) · [Port selection](https://developer.mozilla.org/en-US/docs/Web/API/Serial/requestPort) · [Today's TCP behaviour](../../wifi-tcp.md#select-tcp)

| Function | USB | Wi-Fi |
| --- | --- | --- |
| Status and settings | Shell port MI_02 with a machine-readable session | Local bridge, protected setup channel, separate permission per target device |
| Preview | Open MI_00 only after the start, reserve the mode beforehand | The bridge passes explicitly requested binary frames from the setup channel to the same display |
| Continuous operation | The shell stays usable if the port is free | CAN Edge stays a reading measurement client. No configuration writes on port 5001 |

**First access.**

- Factory-new devices without Wi-Fi credentials are set up first over USB or by prepared provisioning.
- Paired devices that are already in the network can be set up completely on site over Wi-Fi alone.
- If even the very first contact is to work without a cable, the product also needs a way to register for the first time. This wish must be clarified before Wi-Fi is approved.
- The profile import does not copy a pairing.

<a id="t1--steuerung-und-vorschau-auf-einem-gemeinsamen-gerätevertrag"></a>

### T1: Control and preview on a shared device contract

**Files.** New: `docs/xyz-setup-protocol.md`, `tests/fixtures/xyz_setup_v1.json`, `tests/test_xyz_setup_contract.py`, `tools/xyz-setup-transport.js` and `tests/test_xyz_setup_transport.mjs`. Integration points: `main/shell.cpp`, `main/data_stream.cpp`, `main/frames.hpp` and `scripts/capture_xyz.py`.

- [ ] Create contract examples before the device code.
  - A plain `describe → read → status` yields zero measurement frames.
  - A second status request during the preview must not damage the binary frames.
  - Test a wrong device ID, an outdated revision and a repeated start command with the same identifier specifically.
- [ ] Define `SetupTransport.request(message) → Promise<reply>`, `onFrame(bytes)` and `close()`.
  - Device operations are `describe`, `read`, `status`, `validate`, `apply`, `preview.start` and `preview.stop`.
  - The panel assigns replies by `requestId`. A change of session discards pending actions.
  - On mode conflicts the firmware reports the active owner and an allowed next action.
- [ ] Add a machine mode for long configurations. The existing shell has a line buffer of 224 bytes.
  - Use a separate, bounded machine mode that can split messages into fragments and checks completeness.
  - Discard an abort or an oversized message before the full validation.
  - A change back to the terminal restores prompt and echo.
  - Data port commands stay reserved for the present recording protocol.
- [ ] Opening the data port in setup mode must suppress the present automatic start for the reserved session.
  - Give the reservation an expiry time and an explicit release.
  - Check that a cancelled port selection, a recorder running at the same time and a wrongly chosen port cause no new configuration and no permanent lock.
- [ ] Run `python -B -m unittest discover -s tests -p test_xyz_setup_contract.py -v` and `node --test tests/test_xyz_setup_transport.mjs` first against the missing implementation and then against both adapters.
  - Valid sequences give the same replies. Errors cause no side effects.
  - Commit contract examples and adapters together.

<a id="t2--wlan-steuerkanal-und-live-vorschau"></a>

### T2: Wi-Fi control channel and live preview

**Files.** New: `scripts/xyz_setup_bridge.py`, `main/setup_server.cpp`, `main/setup_server.hpp`, `tests/test_xyz_setup_bridge.py`. Integrate through `main/main.cpp`, `main/CMakeLists.txt` and `components/wifi/wifi_station.cpp`. Document how to start the setup, with its dependencies, in `docs/setup.md`.

- [ ] First write tests with a simulated ESP for wrong pairing, aborted apply, forbidden browser origin, oversized messages, slow preview and reconnection. A status request must never open a connection to the classic data port.
- [ ] As an early feasibility test, check mutual device and client authentication over TLS on a separate TCP port, prepared over USB.
  - Bind the device certificate to the device ID. Allow pairing and revocation locally.
  - Stay closed when a check fails.
  - Before the Wi-Fi path becomes binding, assess the test with the real heap minimum, the largest free block, flash use and a running acquisition.
  - [TLS recommendations](https://cheatsheetseries.owasp.org/cheatsheets/Transport_Layer_Security_Cheat_Sheet.html)
- [ ] Bind the bridge to loopback only and use a locally served page, an origin check and a session-bound permission.
  - Allow only paired targets and defined setup operations.
  - Transfer raw data and replies with a length limit and a clear type.
  - Serve control replies before preview frames.
  - If the preview is overloaded, count and report the gap and end the preview if necessary.
  - Keep credentials out of logs, exports and the preview.
  - [WebSocket checks](https://cheatsheetseries.owasp.org/cheatsheets/WebSocket_Security_Cheat_Sheet.html)
- [ ] Treat Wi-Fi changes as a separate, confirmed action.
  - Keep the last reachable network configuration until the same device has reconnected successfully.
  - Undo a failed change and test the recovery over USB.
  - After an unclear reply to `apply`, read device and revision again first.
- [ ] `python -B -m unittest discover -s tests -p test_xyz_setup_bridge.py -v` must confirm all negative cases and the parity with T1.
  - Then check on the board: connection setup under load, status without a stream, and explicit start and stop of both modes.
  - Approve and commit the adapter only after the resource and access tests have passed.

<a id="gemeinsame-regeln-für-zustandsändernde-aktionen"></a>

### Shared rules for actions that change the state

A few clearly separated actions are enough for the first version of the contract. These examples are future messages in the control channel. The profile on disk contains only the transferable parameters and their metadata.

```json
{"op":"validate","requestId":"q101","deviceId":"esp-B","baseRev":7,"changes":{"range_g":8,"monitor.pre_s":3}}
{"requestId":"q101","ok":true,"configRev":7,"effect":"nextCapture","invalidates":["baseline","healthReference"]}
{"op":"apply","requestId":"q102","deviceId":"esp-B","baseRev":7,"changes":{"range_g":8,"monitor.pre_s":3}}
{"requestId":"q102","ok":true,"configRev":8,"activeRev":7,"effect":"nextCapture"}
```

- [ ] In T1, additionally specify separate actions that depend on the capabilities of the device.
  - These are `preview.reserve` and `preview.release` for USB, and `acquisition.start/stop`, `reference.capture/approve/discard`, `rhythm.accept` and `network.stage/confirm`.
  - Stopping the measurement during autonomous operation requires its own explicit order.
  - A changed reference is bound to device ID, mounting version, active profile and the specific run ID.
  - An outdated proposal cannot approve a new reference.
- [ ] In F1 to F3, also provide a simple sequence for the terminal to read, stage, check, apply and discard.
  - For example, `setup begin` opens a draft on the current revision, `setup set monitor.pre_s 3` changes it, `setup check` checks it, `setup apply` confirms it and `setup read` shows the result.
  - Make the same profile format usable for file transfer through a local helper program.
  - Treat single existing shell commands as a complete single change.
  - Error code, field, value range and effect are enough as feedback.
- [ ] In F4 and D1, handle the conflict between monitoring and classic capture unambiguously.
  - New measurement starts increase an acquisition epoch, also after stop and start within the same boot.
  - A change of preview never increases it while the measurement continues.
  - For autonomous data after a reconnection, output a versioned start with device, boot ID, epoch and running index.
  - Classic clients get the old behaviour in classic mode.
- [ ] In autonomous mode, provide a bounded queue for findings and clip parts, with separate counters for acquisition, storage and transport losses.
  - When space is short, discard preview and control clips first. A missing clip stays recognisable at the finding.
  - For later delivery over a separate, versioned gateway channel, use unique keys from device, boot, epoch, data type and index.
  - D5 acknowledges only after permanent storage and removes duplicates.
  - Port 5001 stays unchanged.
  - Do not promise complete delivery without an acknowledgement or after a loss of volatile data.

## Firmware

<a id="f1--gemeinsamen-gerätezustand-für-shell-und-panel-definieren"></a>

### F1: Define a shared device state for shell and panel

- [ ] **Test first.** In `tests/setup_service_test.cpp`, query two simulated builds and an unknown sensor. For the same state, shell and panel must deliver the same values and limits. No read access starts the capture, changes learned values or writes flash.
- [ ] **Implementation.** In `main/setup_service.{hpp,cpp}`, create a transport-independent service for `describe`, `read`, `validate`, `apply`, `preview.start`, `preview.stop` and `status`.
  - Include it in `main/CMakeLists.txt`. `main/shell_commands.cpp` offers the same data in readable form.
  - Report protocol version, settings format and firmware version separately.
  - Distinguish the stable `deviceId` of the ESP from the sensor type ID.
  - Assign replies by `requestId`.
- [ ] `describe` reports key, type, unit, limits or options, write permission, transferability and earliest time of effect for every supported field.
  - Sources are `main/iis3dwb.hpp`, `main/processing.hpp`, `main/monitor.hpp` and `main/presets.cpp`.
  - The fixed FFT size and sample rates stay readable.
  - If the sensor is not detected, report the finding and block actions that depend on the sensor.
- [ ] `read` delivers a consistent state with the `configRev` of the stored set values, the active revision, set and actual values, origin, pending changes and the actual match with a preset.
  - `status` delivers capture, preview, sensor errors, data losses, learning phase, origin of the band and trigger reason with the measurement time.
  - Mark missing measured values explicitly.
- [ ] **Verification.** Include the new C++ host tests with a simulated sensor and storage in `scripts/check_setup.ps1` and run it after every task in addition to `scripts/check.ps1`. Check replies for credentials. **Then commit** as `feat: expose versioned node capabilities and state`.

<a id="f2--alle-schreibwege-gleich-prüfen"></a>

### F2: Check all write paths in the same way

- [ ] **Test first.** In `tests/setup_validation_test.cpp`, check valid limit values and in each case the first invalid value through shell, profile and USB data commands. One invalid field in an otherwise valid package leaves all values, the learning state, the revision and the flash unchanged.
- [ ] **Implementation.** In `main/setup_validation.{hpp,cpp}`, gather the rules from `main/monitor.cpp`, `main/processing.cpp` and `main/xyz_capture.cpp` as the common source for check and description.
  - `validate` forms a complete candidate from the last set values and `changes`. Resolve presets first.
  - Reject unknown, duplicate, write-protected or wrongly typed fields, overflows before type conversion, non-finite numbers and forbidden combinations.
  - Return field, error code and allowed values.
- [ ] Cover the measuring range ±2/4/8/16 g, quantile 0.9–0.999, pre-trigger of at most 10 s, spectrum 0–3600 s and GSVmulti over USB only.
  - Exclude device identity, credentials, location, transport and learned data from the profile transfer.
  - `main/shell_commands.cpp`, `main/data_stream.cpp` and `main/presets.cpp` must not bypass this check when they change the same settings.
- [ ] **Verification.** Check all built-in presets, compare error codes between the ways of operation and prove that repeated `validate` has no side effects. **Then commit** as `feat: validate complete node settings consistently`.

<a id="f3--profile-atomar-speichern-und-wirkung-nachweisen"></a>

### F3: Store profiles atomically and prove their effect

- [ ] **Test first.** In `tests/setup_transaction_test.cpp`, simulate parallel changes with the same `baseRev`, a lost reply, a restart after every storage step, a full flash and damaged records. The state is always completely the old or the new one. Exactly one of the competing changes wins.
- [ ] **Implementation.** Serialise write accesses in `main/setup_service.cpp`.
  - `apply` checks `deviceId`, recognises repetitions by the stored `requestId` and content checksum before it compares `baseRev == configRev`, and validates again.
  - The last identical request gets the same result. Different content with the same ID gets a conflict.
  - Outdated requests require another read.
  - Identical set values trigger no write.
- [ ] In `main/node_store.cpp`, replace the delayed collection of single settings with two versioned NVS slots that hold length, checksum, revision and last request.
  - Write the inactive slot, read it back, check it and only then release it with a permanent selection record.
  - If the outcome of a write is unclear, read the selection again.
  - Report success only after the storage is confirmed.
  - `main/main.cpp` blocks changes and measurement starts until the restore is complete.
- [ ] Check existing `node/settings` v1 (USB as default) and v2, including local settings, completely and migrate them once.
  - Diagnose unreadable or newer formats and prevent the automatic erasure of the NVS partition.
  - Check `node/band` v1 separately for compatibility.
  - Distinguish the adaptive band from a healthy reference approved in future.
  - When sensor, mounting, measuring range or feature data have changed, block outdated learning states, also after a restart.
  - Mark a missing origin.
- [ ] Activate the whole candidate at the latest boundary it requires, for example at the next window or measurement start.
  - Trigger no automatic restart.
  - Report it as active only after the hardware has demonstrably taken it over.
  - After an error, prevent a measurement with mixed values and report the error and the pending set values through `read`.
- [ ] **Verification.** After a lost reply and a restart, compare set values, actual values, revisions and band validity on the device. Within the same boot, prove with the logical write counter that there is exactly one write per effective change of the set values. **Then commit** as `feat: persist and activate node profiles atomically`.

<a id="f4--vorschau-und-autonome-aufnahme-trennen"></a>

### F4: Separate preview and autonomous capture

- [ ] **Test first.** In `tests/preview_session_test.cpp`, play through connection, start, double start, stop by another client, abort, backpressure and reconnection, from idle and during autonomous detection. Without a preview, no measurement data flow in the setup. An autonomous measurement keeps its sample sequence, learning state and open event.
- [ ] **Implementation.** Keep capture ownership and output separate in `main/data_stream.cpp` and `main/xyz_capture.cpp`.
  - `preview.start` checks mode and available data, starts its own capture if needed or joins a compatible running one.
  - Reject incompatible requests with `busy`.
  - `preview.stop` and the end of the connection release only the own preview and end only a capture that was started solely for it.
- [ ] Replace the single command and reply slot in `main/data_stream.cpp` with a bounded queue that assigns replies unambiguously.
  - In `main/processing.cpp` and `main/monitor.cpp`, serve or disable the output queues also without a receiver. Count losses.
  - Make an autonomous start after the restore an explicit option.
- [ ] Keep port 5001 in `main/tcp_port.cpp` read-only.
  - In present TCP operation, the first client starts the capture, a disconnect ends it, and a reconnection begins with INFO and new indices.
  - Keep the existing USB automatic start outside the setup.
- [ ] **Verification.** Check classic operation with `scripts/capture_xyz.py`, and on the board the autonomous detection with a test event during a network failure. Compare FIFO, SPI and loss counters. **Then commit** as `feat: separate preview lifetime from acquisition`.

<a id="einrichtung"></a>

## Setup

<a id="p1--gerät-verbinden-und-vorschau-gezielt-starten"></a>

### P1: Connect the device and start the preview deliberately

- [ ] **Test first.** In `tests/test_xyz_setup.mjs`, play through USB and Wi-Fi with a simulated device.
  - Connecting reads only `describe`, `read` and `status`.
  - Only "Start preview" sends `preview.start`. "Stop preview" sends `preview.stop`.
  - A running autonomous detection stays active.
  - Without the control capability, the start stays blocked.
- [ ] **Implementation.** Provide `tools/xyz-setup.html` as a second offline page next to `tools/xyz-live.html`.
  - `scripts/build_xyz_setup.py` assembles `tools/xyz-setup.template.html` with marked, shared sections from XYZ Live.
  - Separate frame evaluation (`ingest`, `onFrame`), data storage, status and plots (`drawTime`, `drawMonitorTrend`, `drawSpectrum`, `drawEvent`) from the operation that depends on the transport.
  - The present start and STOP logic stays in XYZ Live.
  - Missing section markers must abort the build.
- [ ] **Operation.** The header shows transport, target device, sensor state, active profile with version, measuring range, data quality and learning status.
  - Distinguish the requested from the confirmed preview mode.
  - Monitoring shows window values, learning band, trigger reason and event clip.
  - Offer continuous XYZ curves and spectrum only with a suitable data source.
  - Mark gaps. After an abort, mark the last data as outdated. Empty the buffers when the device changes.
- [ ] **Verification.** Compare both pages offline with the same test frames. Run `node --test tests/test_xyz_live_events.mjs tests/test_xyz_setup.mjs` and check that the page can be built reproducibly.
- [ ] **Commit after the check has passed**: second view and shared measurement display.

<a id="p2--felder-aus-gerätefähigkeiten-ableiten-und-erklären"></a>

### P2: Derive fields from the device capabilities and explain them

- [ ] **Test first.** In `tests/test_xyz_setup.mjs`, check two device descriptions with fixed and selectable parameters. Only supported writable fields get into `changes`. An unknown sensor, missing values and unconfirmed suggestions create no invented default values.
- [ ] **Implementation.** In `tools/xyz-setup.template.html`, store key, group, label, help and presentation per field.
  - Take write permission, value range, unit, options and effect from the device contract.
  - The entry view has profile, measuring range, learning status and test capture.
  - The expert view has thresholds, filters, FFT, times and the raw data budget.

| Origin | Examples | Operation |
|---|---|---|
| Device | Sensor type ID, bus, firmware, active rate, fixed FFT, error counters | Display only, leave unknown information open |
| Test run | Measured rate, peaks, spread, dominant axis, estimated beat | Show source and measurement time, take candidates into the draft one by one |
| Device options | Profile, range, mode, selectable output path, analysis method | Offer only the alternatives the device reports |
| Installer | Plant, measuring point, orientation, bearing designation, learning time, thresholds | Keep site data separate, show limits and units at the field |
| Catalogue or CAN Edge | Bearing orders, speed, load | Show the external origin, allow general monitoring without bearing data |

- [ ] **Help and verification.** An info button explains effect, unit, options and dependencies on hover or focus.
  - Click, touch or Enter keeps it open. A click outside, Close and Esc close it.
  - Check the keyboard focus after Esc.
  - In the browser, add an already supported field through its description alone and test it.
- [ ] **Commit after the check has passed**: field matrix and operating help.

<a id="p3--profil-übertragen-unterschiede-prüfen-und-anwendung-bestätigen"></a>

### P3: Transfer a profile, check differences and confirm the change

- [ ] **Test first.** In `tests/test_xyz_setup.mjs`, import an export of device A into B.
  - Draft, credentials, IDs, location, learned bands and healthy reference are missing from the export.
  - Damaged JSON, an unknown format version, a wrong sensor type and missing capabilities must not cause an unnoticed partial import.
  - The import does not trigger `apply`.
- [ ] **Implementation.** Record the profile format in `docs/xyz-setup.md`.
  - Export only freshly read, active, approved parameters with units, profile name, profile version, format version, sensor type and required capabilities.
  - In `tools/xyz-setup.template.html`, lead import and manual setup to the same draft.
  - Per field, show the actual value, the stored value if known, the draft, source, conflict and required assignment. Let the user accept, correct or discard it.
  - Check connection changes separately, with the possible loss of the connection.
- [ ] **Check and confirmation.** Run `validate` for the changes on the chosen `deviceId` with `baseRev` from `configRev`.
  - Assign replies by `requestId`. Every change invalidates the check.
  - Send `apply` only after an explicit confirmation of the checked difference.
  - Then compare `read` and `status`.
  - Show effective at once, next window, next measurement start, rejected and unclear separately.
- [ ] **Verification.** Between check and confirmation, change a value by shell, change the target or lose the reply. Allow no outdated confirmation and no blind repetition. Read again and check the differences.
- [ ] **Commit after the check has passed**: profile transfer and confirmation dialog.

<a id="p4--konflikte-erklären-und-vor-ort-prüfung-unterstützen"></a>

### P4: Explain conflicts and support the on-site check

- [ ] **Test first.** In `tests/test_xyz_setup.mjs`, cover cases from `main/monitor.cpp`, `main/shell_commands.cpp` and `main/node_store.cpp`. The examples apply to the state of 2026-12-16. The target device and the firmware check remain authoritative.

| Case | Expected reaction |
|---|---|
| Pre-trigger 11 s with a maximum of 10 s, or 6 g with 2/4/8/16 g | An error blocks the change, show valid options |
| Post-trigger 10 s with a maximum event duration of 5 s | Warning: the time limit ends the clip before ten quiet windows. Raise the maximum or shorten the post-trigger |
| Rhythm active | Note: the rhythm replaces the peak and kurtosis triggers, RMS stays active. Confirm the normal stroke |
| Range changes from 2 to 8 g | Show the next measurement start, check whether the present band is still valid and learn again if necessary |

- [ ] **Implementation.** In `tools/xyz-setup.template.html`, show messages at the field and in a linked overview, with consequence and remedy.
  - Warnings allow valid changes.
  - On saturation or data gaps, postpone the check of the reference.
  - Check the test clip with pre-trigger, thresholds and trigger reason.
  - Offer observation mode only when a comparison evaluation is available.
  - Confirm a healthy run at the mounting point separately.
- [ ] **Systematic diagnosis.** In `docs/xyz-setup.md`, keep rules per sensor, signal path, feature and detector, with source, operating state, time of effect, severity and limit tests.
  - With measurement runs, check bandwidth and window resolution, buffers and transport peaks, average data volume, validity of the reference and false notices during load changes.
  - Mark uncertain findings.
- [ ] **Troubleshooting.** If a clip is missing, check step by step: sensor status, FIFO and SPI errors since the start of the test, learning state, active triggers, event flags, buffers and transmission.
  - For each step, show the expected value, the actual value and the next check.
  - For slow wear, later separate the fixed healthy reference, the adaptive band and the drift curve.
  - For a suspected bearing fault, show axis, resonance band, recurring impulses and external speed with their origin.
  - If the data contradict each other, the cause stays open.
- [ ] **Verification.** Replay normal operation, a load change, a test impact and a faulty capture. Check expected warnings, completeness of the clip and approval status. Examine suspected bearing faults separately with independently confirmed fault cases.
- [ ] **Commit after the check has passed**: diagnosis messages and on-site check.

<a id="ergänzungen-zur-feldmatrix-und-diagnose"></a>

### Additions to the field matrix and diagnosis

**Automatic values from the ESP.** The type ID `WHO_AM_I = 0x7B` of the [IIS3DWB](../../../main/iis3dwb.cpp) does not identify an individual device. Report the configured bus, the successful sensor reply and the known pin assignment separately. A physically swapped sensor of the same type can go unnoticed. That is why there is an action "Sensor or mounting changed", which blocks the present comparison. If the orientation of the axes is unclear or the beat is missing, the field stays open.

**Information about the bearing.** Manufacturer, full designation, inner and outer diameter and internal bearing geometry cannot be determined reliably from the XYZ data alone. The installer can enter the designation or known fault orders. The panel may suggest matching catalogue data with their source and have them confirmed. The dimensions alone are not enough to assign a damage. External load and speed are assigned only in CAN Edge. A locally estimated beat stays marked as an estimate even after confirmation.

**Maintainability.** The panel keeps unit format, groups, texts, visibility, suggestions and examples in a declarative description. A generic field can show capabilities that the device already reports. Unknown types stay read-only. For another arrangement or an additional explanation of a supported parameter, a change of the panel source is enough. A new bus access, a new parameter that affects the device or a new algorithm needs a firmware adapter with a binding check. Test the difference with a simulated second sensor type.

- [ ] Map the rule matrix from P4 in `tests/fixtures/xyz_setup_rules.json` with a stable rule code, the origin in code or measurement report, inputs, expected reaction and remedy.
  - For every numeric field, check both limits and values just below and above them.
  - Test all device defaults completely.
  - For larger combinations, cover all pairs of values and add critical groups of three deliberately.
- [ ] Treat the following groups as critical: learning time × horizon × fixed band, spectrum output × band detector × computing load, pre-trigger × following event × stalling receiver, and measuring range × saturation × change of reference.
  - Block unsupported combinations.
  - If only the resolution is poor, the sensitivity unchecked or the data volume high, warn and offer the next suitable check.
- [ ] Derive the suggestion for the measuring range from the peaks and the saturated share of a representative run.
  - With clipped peaks, do not extrapolate the actual peak height. Measure again after a change of range.
  - Derive the suggestion for the clip interval from the data budget and the desired observation time.
  - If the speed is unknown, promise no minimum number of recorded revolutions.
- [ ] In P4, export a local acceptance report with time, device, mounting, set and actual values, reference version, test cases, gaps found and open warnings. Report, profile file and raw clips stay separate. The panel labels results from live operation, replay and simulated draft clearly.

<a id="fehlererkennung"></a>

## Fault detection

The ESP evaluates only its own sensor. D1 to D4 must work with the connection cut. Only CAN Edge brings external measurement series together in time. New methods run in observation mode first. The panel shows the actual finding of the device with its reasons and the limits of the statement. The interfaces and new file names given here are proposals.

<a id="d1--merkmale-detektoren-und-sensorprofile-trennen"></a>

### D1: Separate features, detectors and sensor profiles

- [ ] **Test first.** In `tests/detection_contract_test.cpp`, feed in stored XYZ windows and a simulated slow temperature series.
  - The target for XYZ is unchanged events including axis, reason, limits, trigger index and clip range.
  - Temperature allows a trend in °C but refuses a vibration envelope.
  - A gap or saturation must never appear as a healthy state.
- [ ] **Implementation.** Leave the sensor access in `main/iis3dwb.cpp` and `main/xyz_capture.cpp`.
  - In `main/detection.hpp`, define the handover from `main/processing.cpp` to `main/monitor.cpp` as a `FeatureWindow` with time range, channel, feature, value, unit and quality.
  - `main/presets.cpp` checks sensor capabilities, sample rate, usable band and units against the chosen methods.
  - New sources get their own adapters. Detectors process matching features with bounded memory.
- [ ] **Verification.** Run `tests/test_events.py`, `tests/test_band_v2.py` and the rhythm test with the new contract.
  - 100 ms peak, 1 s window, optional drop detection and confirmed stroke rhythm keep the present dependencies from P4.
  - Check a versioned `Finding` for panel, shell and storage. It includes device, measuring point, acquisition epoch, window index, measurement time, profile, reference, measured value, effective threshold, direction, start/end, reason, quality, confidence of the statement and an optional clip ID.
- [ ] **Commit** the feature contract and regression tests.

<a id="d2--schleichende-änderungen-gegen-eine-feste-gesundreferenz-erkennen"></a>

### D2: Detect creeping changes against a fixed healthy reference

- [ ] **Test first.** In `tests/test_health_reference.py`, secure comparison sequences from `scripts/research/stage_c.py` on `research/stage-c-prototype` (`5d3e0c3`).
  - Check quiet operation, a step, a slow ramp, a return and a restart.
  - The target is the same notice windows and directions as in the prototype, an unchanged reference although the alarm band follows, and no drift verdict without approval.
- [ ] **Implementation.** For one reproducible operating state at first, record RMS, peak and kurtosis per axis from a checked healthy run.
  - Save median, robust spread and quantiles with a version through `main/node_store.cpp` only after explicit approval.
  - In `main/health_trend.cpp`, normalise deviations, smooth them with an EWMA and accumulate them with a CUSUM, separately for rise and fall.
  - Make thresholds, minimum duration, return condition and an optional single clip at the start of a notice configurable.
  - Stage A runs in parallel.
- [ ] **Verification.** After a restart, load a compatible reference and let the trend settle again.
  - Changes of sensor, installation, range or feature definition block the affected comparisons until a new approval.
  - Invalid windows block learning and the update of the trend.
  - Mark load changes and unknown patterns as uncertain.
  - Allow further references only when level, band ratios and stable peaks separate the patterns reliably in independent runs.
- [ ] **Commit** reference management and trend detectors.

<a id="d3--frequenzbänder-und-regelmäßige-xyz-kontrollclips-bereitstellen"></a>

### D3: Provide frequency bands and regular XYZ control clips

- [ ] **Test first.** In `tests/test_band_energy.py`, check a sine per axis, band edges, noise and silence against `scripts/research/band_energy.py` on `research/band-energy-shadow` (`984759e`). The target is twelve band RMS values per second in m/s² without double-counted edge lines, also with the spectrum output switched off.
- [ ] **Implementation.** In `main/spectrum.cpp`, decouple the calculation of the Welch powers from the spectrum output.
  - For the band analysis, normalise the powers correctly per second and axis, sum them and take the square root.
  - The starting bands are 10–200, 200–1,000, 1,000–2,400 and 2,400–4,500 Hz.
  - In `main/monitor.cpp`, request four seconds of XYZ at 10 kHz every ten minutes at first, independent of alarms.
  - Adapt the length to the required number of revolutions when the beat is estimated reliably and the budget is sufficient.
  - Give event clips priority, mark postponed or missing control clips.
- [ ] **Verification.** Check 40,000 XYZ records per complete standard clip and the correct assignment in time when clips overlap.
  - Record block run times, FIFO errors, backlog and free memory.
  - Determine the healthy spread separately per mounting point and band, then apply D2 to approved bands.
  - Examine resonances above the usable band with short native captures.
- [ ] **Commit** band values and control clip requests.

<a id="d4--schwache-periodische-schäden-lokal-untersuchen"></a>

### D4: Examine weak periodic damage locally

- [ ] **Test first.** In `tests/test_envelope.py`, reproduce the modulation ramp from `scripts/research/replay.py::narrowband_trials`.
  - The target in the reference run at 0.012 m/s² is a notice after 23 s in the special replay band 2,400–3,200 Hz and a notice after 25 s from the envelope in the range 102–108 Hz, although no stage A event occurs.
  - At 0.005 m/s², only the narrow carrier band known in advance responded. At 0.002 m/s², no method did.
  - Assess the wider standard band from D3 separately.
  - Document this limit from [`docs/research/detection-improvements.md`](../../research/detection-improvements.md).
  - Add a zero sample, a single impact and a speed change. A single impact is not enough as proof of repetition.
- [ ] **Implementation.** Compare axes and resonance bands with separate calibration clips and confirm the choice.
  - In `main/envelope.cpp`, first band-pass one axis, rectify it, low-pass it and reduce the sample rate.
  - Evaluate peaks, spacing, strength, harmonics and persistence.
  - Check narrow frequency bands in parallel to find weak lines that disappear in the wide band.
- [ ] **Verification.** Compare with `scripts/research/detection.py`, especially aliasing, filter start-up and ambiguous harmonics.
  - Mark repetition rate and possible shaft speed separately as estimates.
  - Show a specific fault hypothesis only with a plausible speed estimate and confirmed bearing orders.
  - Otherwise, depending on the evidence, output "anomaly" or "suspected bearing fault" with open cause, frequency and clip.
  - Synthetic hits do not prove sensitivity in the field.
- [ ] **Commit** the local envelope analysis and edge cases.

<a id="d5--lokale-befunde-auf-can-edge-mit-betriebsdaten-vergleichen"></a>

### D5: Compare local findings with operating data on CAN Edge

- [ ] **Test first.** In the CAN Edge repository, create `tests/test_esp_context.py` with identical findings and speed, load and position data that are shifted in time, outdated, missing or from another plant. The target is unchanged ESP findings and only assignments to the right plant that hold up in time.
- [ ] **Implementation.** Compare the current reading ESP input with the present draft (`f2f06ba` in the CAN Edge repository).
  - Merge the baseline v2 header and channels with new features, reference versions and findings.
  - In `src/can_edge/esp_context.py`, use the measurement time and a common time base with a documented tolerance.
  - Store source, age, time uncertainty and missing context.
  - Keep second values and long-term trends separate by plant, device and acquisition epoch.
- [ ] **Verification.** In `src/can_edge/esp_diagnosis.py`, evaluate control and event clips on further axes and bands.
  - With measured speed and confirmed bearing data, check outer race, inner race, rolling element and cage orders including harmonics.
  - When the speed changes, compare per revolution.
  - Compare the same runs with and without context.
  - Contradictions and uncertain synchronisation must stay visible in the separate gateway finding.
- [ ] **Commit** context assignment and comparison diagnosis in the CAN Edge repository.

<a id="welche-aussagen-die-erkennung-tragen-soll"></a>

### Which statements the detection should support

| Observation | ESP without additional data | Added value of CAN Edge and limit of the statement |
| --- | --- | --- |
| Single impact, high level, clear drop | Stage A reports axis, limit, course and a clip where available | Operating data can explain a planned stop. A drop in level alone does not prove that the machine stands still |
| Missing or additional stroke | Optional rhythm comparison after a stable beat has been confirmed | The operating phase helps to tell a normal pause from a fault |
| Creeping rise or fall | D2 reports a longer lasting deviation from the approved state | Compare the same load and speed ranges. Check changed mounting and process changes as alternatives |
| New noise components, periodic impulses | D3/D4 show band, repetition rate, persistence and quality of the statement | Confirmed bearing data and synchronised speed support a damage hypothesis. The part can still not always be named clearly |
| Imbalance, looseness, gears or changing load | Conspicuous vibration can be recorded. Causes can look similar | Separate mechanical models and comparison cases are required. No general promise of damage type, remaining life or safe shutdown |
| Gap, sensor fault, overload or unknown operation | Quality message with the affected periods. Unusable data stay excluded from the reference | Distinguish data source, transport and change of operation. A missing assessment never counts as a healthy period |

<a id="abnahme-und-übergabe"></a>

## Acceptance and handover

All checks below are planned. Every result includes the software version, device, parameters, reference, data set, expected and observed behaviour and a link to the measurement report. Faults get a reproducible test case.

<a id="a1--einrichtung-auf-zwei-geräten-reproduzieren"></a>

### A1: Reproduce the setup on two devices

- [ ] Start with device A over USB.
  - In the permitted operating state, set up a profile, evaluate a test run, approve the reference, restart the measurement and export the active profile.
  - Import it on device B over Wi-Fi. Before the confirmation, neither the revision nor active settings may change. Afterwards the transferable values must match.
  - B keeps its identity, pairing and network. Its reference has to be checked separately.
- [ ] Repeat the procedure with swapped transports and over the shell.
  - Cover an unknown sensor, a wrong import, an outdated revision, a port conflict, wrong Wi-Fi data, loss of the reply and a power failure at the test device while saving.
  - After the restart there must be a complete valid state or a clear recovery diagnosis.
  - An accidental approval with factory settings is a reason to stop.
- [ ] Compare observation mode, learning progress, a revoked reference, a measurement restart and the actual limit lines with the device log.
  - Check with keyboard, mouse and touch.
  - Test an old client with an old recording and new firmware in the present operating mode.
  - The new panel must clearly show old firmware without a setup channel as incompatible.
- [ ] Record the result in `docs/validation/xyz-setup.md` with a comparison of the profiles and a cleaned acceptance report, and commit the cases that can be automated as regressions.

<a id="a2--laufzeit-speicher-strom-und-datenverluste-getrennt-messen"></a>

### A2: Measure run time, memory, current and data losses separately

- [ ] On the same hardware, check acquisition alone, today's detection, D2, D3, D4 and the whole combination one after the other.
  - Use the same input sequence and the same transport conditions each time.
  - Record the computing time per block, 1 s window and band calculation as median, 99th percentile and maximum.
  - Log both cores, stack reserves, internal heap minimum, largest free block, PSRAM, flash, FIFO, SPI, tags, ring level and loss counters in `docs/validation/xyz-resources.md`.
  - The difference from the respective control measurement is the additional demand.
- [ ] Record voltage and current together at the supply input with external measuring equipment.
  - State the measuring boundary, including the sensor and a regulator if present.
  - Compare Wi-Fi off, connected without a stream, monitoring, full rate, pairing and reconnection.
  - Report mean and peak current, mean power and Wh per operating hour from the measurement series. Without a measurement, the consumption stays open.
- [ ] Check the data budget. As an example, 4 s × 10,000 XYZ records/s × 6 bytes give exactly 240,000 bytes per control clip.
  - Every 10 min, that is 34.56 MB per day without headers.
  - The panel adds the measured basic data rate, event clips, protocol overhead and repetitions separately.
  - Test longer outages with a real backlog. A full-rate buffer for 30 s at 195 KiB/s would already need about 5.7 MiB.
- [ ] Check 1 h each of autonomous monitoring over USB and TCP with regular status requests, events, control clips and a temporary preview.
  - Do a separate disturbance run with a 30 s connection loss, a new TLS setup, a gateway restart and a known event during the outage.
  - Compare local epochs, indices, learning state and events.
  - Also test stop/start within the same boot and repeated delivery after a lost acknowledgement.
- [ ] Approve local monitoring only with zero unexplained acquisition gaps, zero FIFO, SPI and tag errors, no lost test findings within the stated buffer and recognisable losses beyond it.
  - Blocked outputs must not stop the measurement.
  - In the comparison run without artificial disturbances, check 1 h of full rate over USB and over Wi-Fi separately. Approve it as gap-free only with a continuous sample sequence and no abort.
  - If the Wi-Fi fault occurs again, let the panel point to the proven modes and label full rate as experimental.
- [ ] Over at least 26 h, compare the transition of the compact history after 1 h and the removal of old values after 24 h with a reference calculation.
  - Test the limit at seven days with accelerated window sequences.
  - For a profile with seven days of learning, also document a real run until the detection is armed before this use counts as tested over a long time.
  - Commit test tools and measurement results.

<a id="a3--nutzen-belegen-und-freigabe-festhalten"></a>

### A3: Prove the benefit and record the approval

- [ ] In `scripts/research/evaluate_xyz_setup.py` and `tests/test_xyz_setup_evaluation.py`, evaluate the same labelled runs step by step.
  - The comparison groups are stage A, additionally D2, additionally D3, additionally D4, and the combination with D5.
  - For every group, output the reasons for individual hits.
  - Choose parameters only on calibration runs. For the final check, use other runs and, where possible, other machines.
- [ ] Before the evaluation, agree the targets with the operator: permitted false notices per healthy operating hour, the maximum number of missed confirmed faults, the required warning time and the minimum coverage per operating state.
  - Count connected notices as one episode and define the assignment to the confirmed fault in advance.
  - Report unknown or invalid phases separately with their duration.
  - A missed event has no measured warning time.
- [ ] Look separately at normal start-up, run-down, load change, change of mounting, impacts, slow drift and confirmed bearing damage.
  - With a learning run that is already conspicuous, document the limits of the calibration.
  - Without reliable fault cases or agreed targets, new damage classes stay in observation mode.
  - Approval is given per mounting and operating range. Existing alarm rules stay in place until then.
- [ ] Before every approval, run the following checks in the firmware repository. The new test files and the new host test script are created in the tasks above. The gateway tests run separately in the CAN Edge repository.

```powershell
python -B -m unittest discover -s tests -v
node --test tests/test_xyz_live_events.mjs tests/test_xyz_setup_transport.mjs tests/test_xyz_setup.mjs
powershell -ExecutionPolicy Bypass -File scripts\check_setup.ps1
powershell -ExecutionPolicy Bypass -File scripts\check.ps1
```

- [ ] Write the user documentation and publish the approvals.
  - In `docs/xyz-setup.md`, bring together the sequence of steps for installers, shell examples, profile format, troubleshooting and the return to the previous configuration.
  - In `docs/validation/xyz-detection.md`, publish the approval matrix with the states "checked", "observation only", "blocked" and "open". For every entry, name evidence, limits and the next check needed.
  - Commit test results, instructions and fallback procedures together.

**Completion criterion.** An installer can set up a second installation without help from a developer, prove its active settings and recognise on site whether the node measures reliably, is still learning or has given reasons for a message. For every approved detector it is traceable which fault cases it detected or missed in permitted operation, and what CAN Edge contributes in addition.
