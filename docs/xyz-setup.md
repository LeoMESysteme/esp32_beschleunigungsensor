# XYZ Setup page

[Project overview](../README.md) · [Setup protocol](xyz-setup-protocol.md) · [USB interfaces](usb-schnittstellen.md) · [Live view](live-view.md) · [Validation](validation/xyz-setup.md)

`tools/xyz-setup.html` shows how a node is set and what it is doing. Open the file in a current Chrome, Edge or Firefox on a computer. It works offline.

**The page only reads.** Connecting starts no measurement and changes no setting. Changing settings and a signal preview follow later ([plan](superpowers/plans/2026-12-16-xyz-setup-und-fehlererkennung.md)).

## Connect

1. Plug the XIAO into the computer.
2. Close terminals and pages that use the shell port.
3. Select **Connect USB** and choose a XIAO port.

The browser shows two XIAO ports with similar names. The page needs the [shell port](usb-schnittstellen.md#2-recognise-the-ports) (`MI_02`). If you pick the data port, the page closes it before the node starts a recording, and you choose the other one.

| Message | What to do |
| --- | --- |
| The port could not be opened | Another program or page uses the shell port. Close it |
| This is not the shell port | Choose the other XIAO port |
| This firmware has no setup command | Update the firmware |
| The node did not answer | The page tries again every 5 s. If it stays, disconnect and connect again |
| The USB connection was lost | Check the cable. The page keeps the last values and shows them in gray |

**Simulate** shows the examples of the protocol without a node. They are labelled as simulated.

## Read the page

- **Overview:** node, sensor, preset, measuring range, data quality and monitoring. *Paused* means that no capture runs, so the node monitors nothing at the moment.
- **Settings:** *Set* is the requested value, *Active* the value in use. A highlighted row waits for the moment in *Change applies*. A dash means that the node does not know the value yet.
- **Source:** *Default* and *Preset* are found by comparing the values. *Changed* differs from both. *Firmware* cannot be changed.

The page reads the values again every 5 s. Names and units of the settings are explained in the [USB interfaces](usb-schnittstellen.md#shell-commands).

## Change the page

`tools/xyz-setup.html` is a built file. Edit its sources, then build and test:

| File | Content |
| --- | --- |
| `tools/xyz-setup.template.html` | Layout and page code |
| `tools/xyz-setup-model.js` | Session, labels, groups and number formats |
| `tools/xyz-setup-transport.js` | USB connection and simulated node |
| `tools/xyz-live.html` | Shared styles between `@shared` and `@end` markers |

```powershell
python scripts/build_xyz_setup.py
node --test tests/test_xyz_setup.mjs tests/test_xyz_setup_transport.mjs
python -B -m unittest discover -s tests -p test_build_xyz_setup.py
```

Build the page again after a change of the shared styles or of `tests/fixtures/xyz_setup_v1.json`. A new setting of the firmware appears without a change of the page, with its key as the name.
