# XYZ setup protocol

[Project overview](../README.md) · [USB interfaces](usb-schnittstellen.md) · [Setup page](xyz-setup.md) · [Implementation plan](superpowers/plans/2026-12-16-xyz-setup-und-fehlererkennung.md) · [Validation](validation/xyz-setup.md)

A program or a person can ask the node what it can do, how it is set and what it is doing. The shell port answers both from the same code: a program gets one line of JSON, a person gets the same values as text.

**Protocol 1 only reads.** No request starts a capture, changes a setting, touches the learned band or writes flash. Changing settings and starting a preview follow later. Until then the node refuses these operations with `notSupported`.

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

The node checks the JSON syntax of the whole line and ignores members it does not know. A line can hold 224 characters, which is enough for every operation of protocol 1.

Every reply starts with the same members:

| Reply member | Meaning |
| --- | --- |
| `protocol` | `1`. Changes when old programs would misread a reply. New members do not change it |
| `requestId`, `op` | From the request, `null` after `badRequest` |
| `ok` | `false` adds `error` and nothing else follows except the two IDs |
| `deviceId` | `esp-` and the base MAC address of the ESP32. It stays with the module, also when the sensor is replaced |
| `bootId` | Random, changes with every restart |

| `error` | Reason |
| --- | --- |
| `badRequest` | No valid JSON object, `op` or `requestId` missing, duplicated or malformed |
| `wrongDevice` | `deviceId` belongs to another node |
| `unknownOperation` | The firmware does not know `op` |
| `notSupported` | The operation exists in the protocol, but not in this firmware. `describe` lists it as `false` |
| `replyTooLong` | The reply does not fit the 8 KB buffer |

## Operations

`null` always means "not known" or "not available", never zero.

### describe

- `firmware`: `version` (git describe of the build), `idf` and `settingsFormat`, the layout number of the saved settings. Protocol, settings format and firmware have separate versions.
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
- `presets`: name, summary and warning.
- `fields`: every setting by its key.

| Member of a field | Meaning |
| --- | --- |
| `type` | `boolean`, `integer`, `number` or `choice` |
| `unit` | `null` for none |
| `min`, `max` | For changeable numbers. `null`: the firmware has no limit |
| `options` | For a changeable `choice` |
| `writable` | `false` for fixed values and while the sensor blocks the field. Writing also needs `operations.apply` |
| `blocked` | Only when blocked: the sensor problem |
| `transferable` | May be copied to another node with a profile. Not transferable are the host connection (`data.*`), the SPI settings of this wiring and the resampler |
| `effect` | Earliest effect of a change: `now`, `nextWindow` (1 s), `nextCapture` or `fixed` |

### read

- `configRev`, `activeRev`: `null` in this version. The saved settings have no revision number yet.
- `stored`: what is in flash. `unsavedChanges` is `true` from a change until the node has saved it, usually after 2 to 4 s. `writes` and `bandWrites` count since boot.
- `preset`: the preset applied last, and the one that equals the current settings. They differ after a manual change.
- `pending`: keys whose set value is not active yet.
- `fields`: for every setting
  - `set`: the requested value
  - `active`: the value in use, `null` if it is not known. Monitor settings are not known before the first window after a restart, and the resampler in use is not published.
  - `origin`: found by comparison, `preset` (equals the preset applied last), `default` (equals the firmware default), `custom` or `fixed`
  - `suspended`: only for `spectrum.interval_s`. The monitoring profile computes no spectra, so the interval waits for a full-rate capture and is not `pending`.

### status

- `uptimeUs`: time base of every `measuredAtUs`. There is no wall clock.
- `acquisition`: `state`, `profile` and `samples` of the current or last capture, `rateHz` estimated from the sensor's frequency trim.
- `preview`: `null`. The node has no separate preview yet. The program on the data port is the only consumer.
- `errors`, `losses`: counters of the current or last capture. `eventFrames` counts since boot.
- `learning`: `phase`, learned windows, `bandSource` (`learned` or `restored` after a restart) and `rhythm`. The phase belongs to the window at `measuredAtUs`. After a capture starts, it still shows the previous capture until the first window is complete.
- `trigger`: the last event start since boot, also after the event has ended. `reason` is `above`, `below`, `rhythmMissing`, `rhythmExtra` or `rhythmStrength`. Rhythm alarms have no axis, feature or threshold.
- `window`: RMS, peak and kurtosis of the last complete 1 s window for X, Y and Z. Kurtosis is `null` without variance.

RMS and peak are in m/s².

## Privacy

No reply contains Wi-Fi names, passwords or addresses. `deviceId` contains the MAC address of the module.

## Change the protocol

1. Change `main/setup_service.cpp` and the tests in `tests/setup_service_test.cpp`.
2. Run `scripts\check_setup.ps1 -UpdateFixtures` and review the diff of the examples.
3. Run `python -B -m unittest discover -s tests -p test_xyz_setup_contract.py -v`.
4. Update this page.
