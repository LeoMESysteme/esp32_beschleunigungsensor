# GSVmulti XYZ monitoring

[Project overview](../../README.md) · [Quickstart](../quickstart.md) · [USB interfaces](../usb-schnittstellen.md) · [Firmware bring-up](erste-inbetriebnahme.md) · [Troubleshooting](../glossar-fehlersuche.md)

GSVmulti is a Windows measurement program for the amplifiers of ME-Meßsysteme. With the XYZ session below it shows X, Y and Z in mg at 10 Hz. The 10 Hz stream is a **snapshot** for monitoring. For the full waveform record with [the Windows logger](../../scripts/capture_xyz.py) or the [live view](../live-view.md).

**Status 2026-12-22:** checked against the firmware in `main`. GSVmulti works over USB only. If the node sends over TCP, run `output usb` first.

```mermaid
flowchart LR
    A["Raw mode<br/>(default)"] -- "close data port,<br/>mode gsvmulti" --> B["GSVmulti mode"]
    B -- "open data port in GSVmulti,<br/>stream on" --> C["Streaming<br/>10 lines per second"]
    C -- "stream off, close port,<br/>mode raw" --> A
```

## Steps

The commands in the second column are typed in the [shell](../usb-schnittstellen.md#3-open-the-shell). The examples use `COM10` for the shell. The supplied session file expects the data port on `COM11`. Use your numbers.

| Step | Do | Command or action |
| --- | --- | --- |
| 1 | Close every program that uses the data port | Recorder, live view and terminals |
| 2 | Switch the data port to text | In the shell: `mode gsvmulti` |
| 3 | Open the XYZ session in GSVmulti 2.03 Pro | File [`gsvmulti-xyz.ucf`](gsvmulti-xyz.ucf) |
| 4 | Start the output with the data port open | In the shell: `stream on` |
| 5 | Start the display | In Recorder Yt: *Start Measuring*. *Start Recording* saves a recording |
| 6 | Go back to full-rate capture | In the shell: `stream off`. Close the GSVmulti data port. Then `mode raw` |

Expected replies: `ok mode gsvmulti`, `ok stream on`, `ok stream off`, `ok mode raw`. The mode is saved in flash: a XIAO left in `gsvmulti` mode starts in it again after a restart, while `stream on` is needed every time. For `busy` or `error` replies see the [list of replies](../usb-schnittstellen.md#replies).

## Set the COM port

The session file uses **COM11**. If Windows gave your data port another number, edit a **copy** of the session file and change all three `ComNr` entries and `UserDevice.ComNo` to your number.

## Text format

The UserDefined format in GSVmulti uses 115200 baud, 8N1, a percent prefix, three semicolon-separated numeric values with a decimal point and CRLF. Positions 1, 2 and 3 map to X, Y and Z. Set the GSVmulti scaling to **1**, because the firmware already sends mg.

One line looks like this. It has a fixed length of 35 characters, including CR and LF:

```text
%+00000.061;-00000.122;+00999.424
```

The values are X, Y and Z in mg. At ±2 g they range from −1998.848 to +1998.787 mg; at ±16 g (`range 16`) from −15990.784 to +15990.296 mg, which still fits the five integer digits. More details in [USB interfaces](../usb-schnittstellen.md#43-gsvmulti-mode-the-text-format).

## If it does not work

| Symptom | Fix |
| --- | --- |
| `busy close data port before switching` | Close the data port in every program, then repeat `mode gsvmulti` |
| `error data port closed` | Open the data port in GSVmulti before `stream on` |
| `error select gsvmulti first` | Run `mode gsvmulti` first |
| No values in GSVmulti | Check that the COM number in the session matches the data port |
| `error select USB for GSVmulti` | The node sends over TCP. Run `output usb`, then repeat |
| `error sensor unavailable or not ready` | The sensor did not answer or its setup failed. If `status` shows an ID other than `0x7B`, check the [wiring](../hardware/verdrahtung.md). Then restart the node |
| Values stop now and then | `status` counts skipped lines as `missed ticks`: no fresh sample was ready or the PC did not collect the last line |

## Related pages

- [Text format, character by character](../usb-schnittstellen.md#43-gsvmulti-mode-the-text-format)
- [Shell commands](../usb-schnittstellen.md#shell-commands)
- [Which program may use which port?](../usb-schnittstellen.md#6-which-program-may-use-which-port)
