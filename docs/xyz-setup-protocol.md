# XYZ setup protocol

[Project overview](../README.md) · [USB interfaces](usb-schnittstellen.md) · [Setup page](xyz-setup.md) · [Implementation plan](superpowers/plans/2026-12-16-xyz-setup-und-fehlererkennung.md) · [Validation](validation/xyz-setup.md)

A program or a person can ask the node what it can do, how it is set and what it is doing. The shell port answers both from the same code: a program gets one line of JSON, a person gets the same values as text.

**This firmware reads, checks, applies and previews.** `validate` tells whether a change would be accepted, [`apply`](#apply) makes it and saves it as one revision. [`preview.start`](#previewstart-and-previewstop) asks for measuring data on the data port; it starts a capture only for itself or shares one that runs, and never touches the learned band. Changes from the shell, the data port and presets are saved as revisions too, and `read` reports them.

The examples in [`xyz_setup_v1.json`](../tests/fixtures/xyz_setup_v1.json) are part of this specification. The host test compares them byte by byte with the firmware code, and simulators should use them.

## Use it in the shell

| Command | Shows |
| --- | --- |
| `setup describe` | Firmware, sensor, operations, all settings with limits, presets |
| `setup read` | Set and active value of every setting, what is saved, which preset matches |
| `setup status` | Capture, errors, losses, learning, last trigger, last window |

`-` means that the node does not know the value.

## Use it from a program

Open the [shell port](usb-schnittstellen.md) (`MI_02`) and send one line:

```text
setup {"op":"read","requestId":"q4","deviceId":"esp-0123456789ab"}
```

1. The shell echoes the line. Its echo starts with the prompt or with `setup`.
2. The reply is the next line that **starts with `{`**. It ends with CR LF.
3. The prompt `iis3dwb> ` follows.

| Request member | Meaning |
| --- | --- |
| `op` | Operation, see below. Required |
| `requestId` | Comes back in the reply. 1 to 32 characters from `A-Z a-z 0-9 - _ .`. Required |
| `deviceId` | If present, only this node answers the request. Others reply `wrongDevice` |
| `changes`, `preset`, `baseRev` | For [`validate`](#validate) and [`apply`](#apply) |

The node checks the JSON syntax of the whole request and ignores members it does not know. A line can hold 224 characters. That is enough for a few changes, not for a complete profile: send longer requests [in a frame](#long-requests-in-a-frame).

### Long requests in a frame

The shell's machine mode takes one request of up to 2048 bytes. Send a header line, then exactly the announced bytes:

```text
setup frame <length> <crc32>
<length bytes of JSON>
```

- `length`: decimal, the number of bytes after the header line's CR or CR LF.
- `crc32`: eight hex digits, CRC-32 as in zlib and Ethernet (`zlib.crc32` in Python) over these bytes.
- The node echoes the header line, but not the request. The request may contain line ends.
- The reply follows as for a line, then the prompt. Afterwards the shell is a normal terminal again.

The node drops the request before it reads it and answers with `requestId` and `op` `null`:

| `error` | Reason |
| --- | --- |
| `incomplete` | Ctrl-C, more than 1 s without a byte, or the port closed |
| `tooLong` | `length` is larger than 2048. The node still takes the announced bytes, so nothing of them runs as a command |
| `badChecksum` | The CRC-32 does not match |

A header with another form, for example a missing or seven-digit checksum, is no frame. The shell then treats the line as a normal command.

Every reply starts with the same members:

| Reply member | Meaning |
| --- | --- |
| `protocol` | `1`. Changes when old programs would misread a reply. New members do not change it |
| `requestId`, `op` | From the request, `null` after `badRequest` |
| `ok` | `false` adds `error`. After the two IDs nothing else follows, except for [errors of one setting](#errors-of-one-setting) and refused [preview](#previewstart-and-previewstop) and [acquisition requests](#acquisitionstart-and-acquisitionstop) |
| `deviceId` | `esp-` and the base MAC address of the ESP32. It stays with the module, also when the sensor is replaced |
| `bootId` | Random, changes with every restart |

| `error` | Reason |
| --- | --- |
| `badRequest` | No valid JSON object, or a member of the request is missing, duplicated or malformed |
| `wrongDevice` | `deviceId` belongs to another node |
| `unknownOperation` | The firmware does not know `op` |
| `notSupported` | The operation exists in the protocol, but not in this firmware. `describe` lists it as `false`. Firmware before F4 answers `preview.start` and `preview.stop` with it. Firmware that does not know an operation at all, such as `acquisition.start` before 2026-12-30, does not list it and answers `unknownOperation` |
| `busy`, `unavailable`, `notOwner` | See [preview](#previewstart-and-previewstop) and [acquisition](#acquisitionstart-and-acquisitionstop). `busy` is also an [error of one setting](#errors-of-one-setting) for `validate` and `apply` |
| `replyTooLong` | The reply does not fit the 8 KB buffer |
| `staleRevision`, `requestIdReused`, `notSaved` | See [`apply`](#apply) |
| `incomplete`, `tooLong`, `badChecksum` | See [frames](#long-requests-in-a-frame) |

## Operations

`null` always means "not known" or "not available", never zero.

### describe

- `firmware`: `version` (git describe of the build), `idf` and `settingsFormat`, the layout number of the saved settings. Protocol, settings format and firmware have separate versions. Format 4 added `acquisition.autostart` to the two-slot settings record, format 5 `monitor.impact_z`. A slot of format 3 or 4 is read with the same revision and the missing settings off. The next save writes format 5. See [how settings are saved](firmware/einsatzprofile.md#3-saved-settings-and-band).
- `sensor`: `state`, `type` and the WHO_AM_I value `id`. The sensor has no serial number, so `deviceId` identifies the node.

| `sensor.state` | Meaning |
| --- | --- |
| `ok` | Recognised, can measure |
| `initialising` | The node is starting |
| `notDetected` | No answer on SPI (ID `0x00` or `0xFF`) |
| `unknown` | An unsupported sensor answers |
| `failed` | Recognised, but the setup or the FIFO failed. A restart is needed |

- `measurement`: whether a capture can start, and the `reason` if not.
- `operations`: which operations this firmware supports.
- `presets`: name, `summary`, `warning` and `values`, the setting of every key the preset sets.
- `fields`: every setting by its key.

| Member of a field | Meaning |
| --- | --- |
| `type` | `boolean`, `integer`, `number` or `choice` |
| `unit` | `null` for none |
| `min`, `max` | For changeable numbers. `null`: the firmware has no limit |
| `options` | For a changeable `choice` |
| `writable` | `false` for fixed values and while the sensor blocks the field. `apply` also needs `operations.apply` and does not write `data.*` |
| `blocked` | Only when blocked: the sensor problem |
| `transferable` | May be copied to another node with a profile. Not transferable are the host connection (`data.*`), the SPI settings of this wiring and the resampler |
| `effect` | Earliest effect of a change: `now`, `nextWindow` (1 s), `nextCapture` or `fixed` |

### read

- `configRev`: revision of the set values. Every change from the shell, the data port or a preset that alters a value adds one, a change to the same values none. `0`: the firmware defaults of a node that has never saved settings. After a restart it continues with the saved revision.
- `activeRev`: `configRev` once every value of it that the node can know is in use. `null` while a value waits for the next window or capture, or before the node knows it, for example before the first window after a restart.
- `stored`: what is in flash.

| Member of `stored` | Meaning |
| --- | --- |
| `settings` | Flash holds settings this firmware can read |
| `unsavedChanges` | `configRev` is not saved yet. The node saves a change at once. It stays `true` after a failed save until the next change is saved |
| `loadedAtBoot` | The settings came from flash at this boot |
| `writes`, `bandWrites` | Saves that reached flash since boot. One per revision, plus one for a migration |
| `band` | Flash holds a band |
| `errors` | Failed saves since boot |
| `savedRev` | Revision in flash, `null` without saved settings |
| `boot` | What the node found at boot: `none`, `slots`, `migrated` (settings of older firmware, copied once), `unreadable`, `newer` (both: defaults, saving blocked, nothing erased), `unavailable` (NVS cannot be used) |
| `problem` | `null`, or the last storage problem: `writeFailed`, `verifyFailed`, `selectFailed`, `blocked`, `fallback` (one copy was damaged, the other complete copy is in use), `legacyUnreadable`, `nvsNoFreePages`, `nvsNewVersion`, `nvsFailed` |
| `bandProblem` | `null`, or why the saved band is not used: `otherRange`, `otherSettings`, `unreadable`, `rangeChanged` (the range changed while the band went on, so it is no longer saved) |
| `legacyChanged` | `true`: older firmware changed its settings (`node/settings`) after the migration or the last save of this firmware, for example after a flash back and forth. The node keeps the slots and does not take those values over. Compare them and set them again if they are wanted; the next saved change clears it. The shell `store` shows the same |

- `preset`: the preset applied last, and the one that equals the current settings. They differ after a manual change.
- `pending`: keys whose set value is not active yet.
- `activation`: `waiting`, when the set values become active as a whole (`nextWindow`, `nextCapture` or `null`), and `problem`: `null`, or `sensorSetup` when the sensor refused the range or the SPI clock at the start of the capture. The capture then records nothing and stops; the set values wait for the next capture.
- `fields`: for every setting
  - `set`: the requested value
  - `active`: the value in use, `null` if it is not known. Monitor settings are not known before the first window after a restart, and the resampler in use is not published.
  - `origin`: found by comparison, `preset` (equals the preset applied last), `default` (equals the firmware default), `custom` or `fixed`
  - `suspended`: only for `spectrum.interval_s`. The monitoring profile computes no spectra, so the interval waits for a full-rate capture and is not `pending`.

### status

- `uptimeUs`: time base of every `measuredAtUs`. There is no wall clock.
- `acquisition`: `state`, `profile`, `owner` and `epoch` of the current or last capture, its `samples`, and `rateHz` estimated from the sensor's frequency trim. `owner` is `classic` (a program on the data port started it), `autonomous` (the detection started with the shell `acquisition start`), `preview`, `gsvmulti` (the GSVmulti text stream, shell `stream on`), or `null` without a running capture. `epoch` counts capture starts since boot, GSVmulti captures included. `errorStops` counts the captures of the detection that ended by an error since boot, `lastError` names the last reason or is `null`, and `restarting` is true while the detection waits to [start again](firmware/einsatzprofile.md#3-saved-settings-and-band).
- `preview`: `null`, or the preview as in the reply to `preview.start`.
- `errors`, `losses`: counters of the current or last capture. `eventFrames` counts since boot. `preview` counts windows and event frames a preview did not get because it fell behind, `previewStalls` previews that ended because they took nothing for 5 s, both since boot.
- `learning`: `phase`, learned windows, `bandSource` (`learned` or `restored` after a restart) and `rhythm`. The phase belongs to the window at `measuredAtUs`. After a capture starts, it still shows the previous capture until the first window is complete.
- `trigger`: the last event start since boot, also after the event has ended. `reason` is `above`, `below`, `sustained` (a sustained rise of [impact rule B](firmware/impact-rule-firmware.md); `threshold` is then the body trigger), `rhythmMissing`, `rhythmExtra` or `rhythmStrength`. Rhythm alarms have no axis, feature or threshold.
- `window`: RMS, peak and kurtosis of the last complete 1 s window for X, Y and Z. Kurtosis is `null` without variance.

RMS and peak are in m/s².

### validate

Checks a change without making it. The same request gives the same answer as often as you like.

```text
setup {"op":"validate","requestId":"q13","preset":"rail-bogie","changes":{"monitor.k":5}}
```

| Request member | Meaning |
| --- | --- |
| `preset` | Name of a preset. Its values are taken first |
| `changes` | Object with setting keys and new values, applied on top of the preset. At most 32 |
| `baseRev` | Optional, a whole number or `null`. Checked for its form only. `apply` compares it with `configRev` |

At least one of `preset` and `changes` is required. The node builds the complete set of settings from its current set values, the preset and the changes, and checks all of it.

When the change would be accepted:

| Reply member | Meaning |
| --- | --- |
| `configRev` | Revision the check was made against |
| `changed` | Keys whose set value would become a different one |
| `effect` | When all of these changes apply: `now`, `nextWindow` or `nextCapture`. `null` when nothing changes. Also `nextCapture` for a window setting while an earlier change waits for the next capture, because that holds it back. Back to the values in use: `now` |
| `invalidates` | `baseline`: `monitor.learn_s`, `monitor.mode` or `monitor.impact_z` starts learning anew at the next window. After a change of `range_g` the node goes on with its band, but does not load a band saved at the old range after a restart. `rhythm`: the impact rhythm must be trained again |

#### Errors of one setting

The reply names the first problem in `error`, `field` (the key from the request), `reason` (the sensor problem when `blocked`, `restoring` when `apply` is `busy` because the saved settings are not loaded yet, otherwise `null`) and `allowed`. `problems` lists every problem with these four members, the first one included. A change that failed is left out of the further checks, so a conflict with it is not reported twice.

| `error` | Reason | `allowed` |
| --- | --- | --- |
| `unknownField` | The firmware has no such setting | `null` |
| `duplicateField` | The setting appears twice in `changes` | `null` |
| `readOnly` | The setting is fixed | `null` |
| `wrongType` | For example text instead of a number, or 2.5 for a whole number | `type`, `unit` and limits or `options` |
| `outOfRange` | Outside `min` to `max`, or too large for the setting | as above |
| `notAllowed` | Not one of the `options`. Also for an unknown preset, then `field` is `preset` | as above |
| `conflict` | Does not fit another setting: `gsvmulti` needs `usb` | `options` that fit |
| `blocked` | Needs a working sensor | `null` |
| `busy` | Not while a capture runs: `sensor.spi_*` and `data.*` | `null` |

An accepted change can still be refused later, for example when a capture starts in between. `data.mode` and `data.output` also need a closed data port, which `validate` does not check.

### apply

Checks a change like `validate`, then makes it and saves it as one revision.

```text
setup {"op":"apply","requestId":"q25","deviceId":"esp-0123456789ab","baseRev":0,"changes":{"range_g":8,"monitor.pre_s":3}}
```

| Request member | Meaning |
| --- | --- |
| `deviceId` | Required |
| `baseRev` | Required: the `configRev` of the `read` the change was prepared on |
| `preset`, `changes` | As for `validate`. At least one of them |

The node handles one request after the other:

1. **Repetition.** It keeps the `requestId` of the last applied request with a CRC-32 of its `baseRev`, `preset` and `changes`. The same request again gets the same reply and changes nothing. After a restart it still gets its `configRev`, as flash keeps the `requestId` with the revision it made, until another change follows. Other content under this `requestId` gets `requestIdReused`. Use a new `requestId` for every new change.
2. **Revision.** `baseRev` other than `configRev`: `staleRevision` with the current `configRev`. Something else changed the settings; read them again and prepare the change anew. Of two programs that send a change on the same revision exactly one succeeds.
3. **Check.** As for `validate`, with every problem in `problems`. `data.mode` and `data.output` are `readOnly` here. They need a free data port and have their own request, [`connection.apply`](#connectionapply).
4. **Save.** The new values become one revision, and the node replies once it is saved. A refused request changes nothing and is not remembered.

| Reply member | Meaning |
| --- | --- |
| `configRev` | The revision of the change, or the current one when nothing changed |
| `activeRev` | As for `read`: `configRev` once all of it is in use, otherwise `null` |
| `effect` | When the change becomes active, as for `validate`. After a restart, what still waits |

The node takes the complete set of values at once, never part of them:

- Without a capture: at once. The range and the SPI settings reach the sensor at the next capture start.
- During a capture: changes that need the next window wait for the end of the current window. A change that needs the next capture also holds back every other changed value until the next capture start. `read` shows the old values as `active` and `activation.waiting` until then.
- The node never restarts itself, and never stops or starts a capture for a change.

| `error` | Reason |
| --- | --- |
| `staleRevision` | `baseRev` is not the current revision. The reply adds `configRev` |
| `requestIdReused` | The last applied request had this `requestId` with other content |
| `notSaved` | The change is in use, but flash refused it. The reply adds `configRev` and `reason`: a `stored.problem` value, `unavailable`, `timeout`, or `notSaved` when `store forget` erased the settings and this request changed nothing that would save them again. A restart brings back the last saved revision, or the defaults after `store forget` |

### preview.start and preview.stop

A preview gives the setup page measuring data without a recording program. The node sends it on the data port of the current output (USB data port `MI_00`); without a preview, nothing measured reaches the setup client.

```json
{"op":"preview.start","requestId":"p1","profile":"monitoring"}
{"op":"preview.stop","requestId":"p2","previewId":"p1"}
```

| Request member | Meaning |
| --- | --- |
| `profile` | `preview.start`, optional: `full` or `monitoring`. Without it the preview takes the profile of a running autonomous capture, otherwise the one of the shell mode, as a program on the data port does |
| `previewId` | `preview.stop`, required: the `requestId` of the `preview.start` |
| `deviceId` | Optional, as for every request |

`preview.start` reserves a preview for 10 s and answers with a random `token` of eight hex digits. The client then opens the data port and sends the claim line `PREVIEW <token>` at once, before the 350 ms in which a classic program chooses its profile. Only the connection that sends the right token in time becomes the preview; every other connection is a classic program as before, also during the reservation, and the claim line of a classic session or with a wrong token is ignored like any unknown line. A port that stays open after a preview ended takes a new claim for the next `preview.start`. Without that claim nothing starts, and closing the port keeps the reservation.

On the claim the preview begins: if no capture runs, it starts its own; if the autonomous detection runs (always in the monitoring profile) and the request named no other profile, it shares that capture. If a capture of the program before still stops, the preview begins once it has ended. Nothing is sent on the open port before the claim: on Windows, pyserial raises DTR before it empties its receive buffer, so frames sent on DTR can be lost. The claim line comes after the client opened the port, so the preview sends from the claim on; a full-rate capture fills its ring of 2048 blocks in about 4.9 s and cannot wait long. After the claim the port takes no other command. If the capture cannot start, the port gets one ERROR frame (`sensor unavailable` or `sensor not ready`) and the preview ends.

A repeated `preview.start` with the same `requestId` answers the same, with the same token; one with another `requestId` is `busy` while the first preview lives. The token is not secret from someone who can read the shell port; it keeps programs that open the data port by chance from becoming the preview.

The preview ends with `preview.stop` of its owner, when the port closes, when no connection claims it within 10 s, or when the port takes nothing for 5 s (`losses.previewStalls`). It then stops only a capture it started; a shared capture runs on with its sample index, learned band and open event. A preview of its own capture ends with the final STATUS, a shared one without.

A taken request answers with:

- `preview`: `state` (`reserved` until the claim, then `streaming`), `profile`, `capture`: `own` or `shared`, and after `preview.start` the `token` of the claim. `status` shows the preview without the token. `null` after `preview.stop`.
- `acquisition`: `owner` and `epoch` of the capture, as in `status`.

| `error` | Reason and added members |
| --- | --- |
| `busy` | Another client holds what the preview needs. `owner`: `preview`, `classic` or `autonomous`. `next`: `wait`, or `preview.start` when a new request with `profile` set to the added member `profile` would share the running capture. `owner` `null` with `reason` `queueFull`: the node had no free slot for the request; try again |
| `unavailable` | The node cannot give a preview now. `reason`: `restoring` (the saved settings are not loaded yet), a `sensor.state` such as `sensorNotDetected`, `gsvmulti` (the data port sends GSVmulti text) or `tcpOutput` (frames go to TCP port 5001, which carries no preview) |
| `notOwner` | `preview.stop` names another preview. `owner` and `next` as for `busy`. The preview keeps running |

**Stream start.** The stream of a preview, and of a classic program that joins the autonomous capture, begins with INFO and then a non-final STATUS with flags `32` that tells the owner, the boot and the capture epoch. See the [frame format](usb-schnittstellen.md#stream-start). Older programs skip it. A classic program on a free capture gets exactly the frames of older firmware.

### acquisition.start and acquisition.stop

They start and stop the capture of the node itself (owner `autonomous`), like `acquisition start` and `acquisition stop` in the shell. That capture always uses the monitoring profile and runs without a connected client.

```json
{"op":"acquisition.start","requestId":"a1","deviceId":"esp-0123456789ab"}
{"op":"acquisition.stop","requestId":"a2","deviceId":"esp-0123456789ab"}
```

`deviceId` is required, because the request changes what a node does after the client has gone. There are no other members.

| Situation | `acquisition.start` | `acquisition.stop` |
| --- | --- | --- |
| No capture | Starts one, if the sensor can measure and the data mode is not GSVmulti | Nothing to stop, `ok` |
| No capture, but a preview is reserved | Starts one for a reserved `monitoring` preview, which then shares it. `busy` for `full` | Nothing to stop, `ok`. The reservation stays |
| The node's own capture runs | Goes on, `ok` with the same `epoch` | Ends |
| A program or the preview shares the node's capture | Goes on, `ok` | Handed to that client, which now ends it. The capture itself goes on. A preview that is only reserved ends it unless it is claimed in time |
| A monitoring capture of a program or the preview runs | The node takes it over without a break. The client keeps its stream | Not touched, `ok` |
| A full-rate capture of a program or the preview runs | `busy` | Not touched, `ok` |
| The data mode is GSVmulti, with or without a stream | `unavailable`, `reason` `gsvmulti` | Not touched, `ok` |

After a capture error the node waits and then starts its capture again (`restarting` in `status`). Every `acquisition.stop` ends this waiting, also when it finds nothing else to stop.

A taken request answers with `acquisition`: `owner` and `epoch`, as in `status`. After a stop the node waits up to 1 s for the end of the capture. `owner` `null` then means that nothing measures. Another owner still has the capture; `autonomous` means that it has not ended yet, and `status` tells when it has.

Neither request changes a setting: `acquisition.autostart` decides about the next boot. A capture that really starts has a new `epoch`, and settings that waited for the next capture come into use with it. A repeated start and a take-over continue the running capture and do neither.

Both may be repeated. After a lost reply, read `status` first: it names the owner, and a person can then decide whether to ask again. The page does not repeat a request by itself, because a program may have joined or started a capture in the meantime.

| `error` | Reason and added members |
| --- | --- |
| `busy` | `acquisition.start` only: `owner` holds a capture that the node cannot take over, or `preview` has reserved one at full rate, or the capture before still ends. `next`: `wait`. `owner` `null` with `reason` `queueFull` as for the preview, for both requests |
| `unavailable` | `reason`: `restoring` for both requests; a `sensor.state` such as `sensorNotDetected`, `sensorNotReady` or `gsvmulti` for `acquisition.start` |

### connection.apply

Selects `data.mode` and `data.output`, like `mode` and `output` in the shell. Request, checks, revision, repetition and reply are those of [`apply`](#apply), with these differences:

```json
{"op":"connection.apply","requestId":"c1","deviceId":"esp-0123456789ab","baseRev":7,"changes":{"data.mode":"monitor","data.output":"tcp"}}
```

- `changes` holds one or both of the two settings. Any other setting is `readOnly`, and a `preset` makes the request a `badRequest`.
- The node takes both values at once or none. So a change from `gsvmulti` over `usb` to `monitor` over `tcp` needs no order. The pair `gsvmulti` and `tcp` is a `conflict`.
- Nothing that runs is disturbed. A change is `busy` while a capture runs, while a preview is open or reserved, and while a program is connected to the data port. Values that the node has already are always accepted.
- A node that waits to start its capture again after an error (`restarting` in `status`) takes the change. With `gsvmulti` it then waits for as long as that format is set, as with `mode gsvmulti` in the shell.
- `effect` is `now`, or `null` when the node had the values already.

| `reason` of `busy` | Meaning |
| --- | --- |
| `null` or `capture` | A capture runs, or a preview is open or reserved. End it, for example with [`acquisition.stop`](#acquisitionstart-and-acquisitionstop) |
| `dataPortOpen` | A program is connected to the data port of the present output. Close it |
| `queueFull` | Too many requests at once. Try again |
| `restoring` | The node has not loaded its saved settings yet |

`validate` checks the values and the running capture, but not the data port. Older firmware answers `unknownOperation` and lists no such operation in `describe`. Wi-Fi itself is set up in the shell with `wifi set`; no request carries a network name or a password.

### Autonomous start after boot

`acquisition.autostart` is a boolean, off by default. Use `describe` to discover it, `read` to see the saved preference, and `validate` and `apply` to check and save it. The shell commands `acquisition autostart on` and `acquisition autostart off` save the same setting.

The new preference is visible immediately in `read` (effect `now`). It is used once per boot, after settings and any compatible learned band have been restored. With a usable sensor and a data mode other than GSVmulti, the node starts a monitoring capture owned by `autonomous`, independently of any connected client. While the sensor is still initialising, the start waits. Otherwise it is skipped for this boot and UART0 logs the reason. `acquisition start` and `acquisition stop`, or the [requests of the same name](#acquisitionstart-and-acquisitionstop), still control this boot's capture. The preference is specific to the node and is excluded from transferred profiles.

## The same rules everywhere

The table in `main/setup_validation.cpp` describes the settings and checks every change to them:

| Path | How it is checked |
| --- | --- |
| Shell: `range`, `spectrum`, `spi`, `resampler`, `trigger`, `preset` | Reply starts with `error` and the error name, or with `busy` |
| Data port: `LEARN`, `MODE`, `HORIZON`, `K` | ERROR frame `error setting out of range: <error> <key>` |
| Settings saved in flash, at the start | An invalid value falls back to its default, the others stay. The corrected values are the next revision |
| `mode` and `output` in the shell, `connection.apply` | The rule that `gsvmulti` needs `usb`. The data stream also needs a closed port and no capture |

A refused change leaves all settings, the learned band and the flash as they were. This also holds for a preset of which only one value is refused.

## Privacy

No reply contains Wi-Fi names, passwords or addresses. `deviceId` contains the MAC address of the module.

## Change the protocol

1. Change `main/setup_service.cpp`, or `main/setup_validation.cpp` for settings and their limits, `main/setup_changes.cpp` for `apply` and the activation, and the tests in `tests/setup_service_test.cpp`, `tests/setup_validation_test.cpp` and `tests/setup_apply_test.cpp`.
2. Run `scripts\check_setup.ps1 -UpdateFixtures` and review the diff of the examples.
3. Run `python -B -m unittest discover -s tests -p test_xyz_setup_contract.py -v`.
4. Update this page.
