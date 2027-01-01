# XYZ Setup page

[Project overview](../README.md) · [Setup protocol](xyz-setup-protocol.md) · [USB interfaces](usb-schnittstellen.md) · [Live view](live-view.md) · [Validation](validation/xyz-setup.md)

`tools/xyz-setup.html` shows how a node is set, what it is doing and what another value would change. Open the file in a current Chrome, Edge or Firefox on a computer. It works offline.

Connecting only reads the node. Select **Start preview** to request measuring data. You can plan settings on the page, let the node check them and [write them](#plan-and-write-a-change) after a review.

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

**Simulate** shows the examples of the protocol without a node. The example *Learning* is one of them with a changed state. They are labelled as simulated. The simulated node also takes changes, so you can try the whole way without risk. Choosing an example starts it from the beginning.

## First start

The guide opens by itself on a node that has never measured and has nothing saved. **First start** in the header opens it at any time. The full view stays below it.

| Step | Done when |
| --- | --- |
| Check the signal | A capture runs, values arrive, and there are no errors, losses or deflections at the measuring range |
| Choose a preset | The chosen preset is in the node and its measuring range is in use. Own changes on top of it are fine |
| Learn normal operation | The node is armed, and you confirmed that the machine ran normally and without a known fault |
| Test with a knock | The node reported an event after it became ready. The page cannot tell your knock from another event |
| Hand over | The node starts by itself after a power cut and you copied the summary: node, preset, learned range, knock test, saved settings |

A step that needs other settings, such as the preset or the start after a power cut, has the button **Review the change**. It fills the plan and opens the review, and you [write it there](#plan-and-write-a-change). The guide itself writes nothing.

A step that needs a measurement has the button **Start capture**, or **Start a new capture** after a preset with another measuring range. Older firmware without these [requests](xyz-setup-protocol.md#acquisitionstart-and-acquisitionstop) gets shell commands instead: copy them, disconnect, paste them into a terminal on the shell port and connect again. Firmware that takes no changes from the page gets commands for everything. The guide continues with the same node until you close the page. A restart of the node and a new learning run ask for the confirmation and the knock again.

## Start and stop the capture

**Start capture** and **Stop capture** stand in the lower row under **Capture and memory**. They control the capture of the node itself, which uses the monitoring profile and goes on when you disconnect.

- **Stop capture** asks once more, because the node then watches nothing until the next start.
- A capture of another program or of the USB preview has no button. Close that program or stop the preview.
- A program that shares the capture of the node keeps it after a stop. The page says so. **Start a new capture** then ends with *No new capture started*: close the program, then select **Start capture**. While the USB preview of the page itself is open, the button for a new capture is locked.
- If the answer of the node gets lost, the page does not repeat the request. It reads the node and says whether it measures. If the connection is lost as well, connect again to see it.
- After a capture error the node waits to start again by itself. **Stop capture** ends this waiting too.
- The buttons change no setting. Whether the node starts by itself after a power cut is the setting *Start monitoring after boot*.

## Preview over USB

1. On a connected node, choose **Monitoring** or **Full rate** under **USB preview**.
2. Select **Start preview**, then choose the other XIAO port, the data port (`MI_00`).
3. The page shows the confirmed profile and capture epoch once it has verified INFO and the stream start. The latest one-second RMS values, learning phase, event and raw sample counts, and frame gaps appear as data arrives.
4. Select **Stop preview** to release the port. An autonomous capture joined by the preview stays active.

The page reserves the preview only after the data port is selected. It opens the port and sends `PREVIEW <token>` with the token from the reservation. The simulator sends example frames through the same parser. The [live view](live-view.md) provides the time plots, spectra and event clips.

## Read the page

The page follows the signal through the node: **Measure**, **Learn**, **Trigger**, **Record** and **Send**. Each station has a picture and its settings.

| Part | Content |
| --- | --- |
| State | **Node:** sensor, capture and data quality. **Machine:** monitoring and last event. Lost data is a fault of the node, not of the machine. While the node learns, the page shows the time that is left. *Paused* means that no capture runs, so the node monitors nothing. The last event stays after it has ended |
| What to look at | Every problem in one sentence, the most important first. **Go to ...** leads to the station. An active event is explained: which value of which direction, its trigger, and the normal range it was compared with. Also names changes that wait, switched-off triggers, deflections at the measuring range and the limits of the preset |
| Stations | Picture and controls. A control shows the value that is set. The line below it names a different value in use |
| Lower row | Preset, last 1 s window, capture and memory. The settings for experts are closed at first |

Every **info icon** explains a term or a setting in plain words: what it is, what a higher and a lower value does, the allowed values and its name in the node. Hover or keyboard focus shows the card. A click keeps it open until you click elsewhere, press Esc or use the small x.

| Picture | What it shows |
| --- | --- |
| Measure | Measuring range and the largest deviation of the last second, to scale. Below it, how often a spectrum is computed |
| Learn | A level that rises slowly. The band follows it or stays, depending on the mode. A sketch |
| Trigger | Margin, normal range and drop triggers on a fixed example curve, a sketch. Below it, the lowest triggers against the values of the last second, on logarithmic scales |
| Record | Raw data of one knock and of the longest event, to scale |
| Send | Both ways out of the node and the form of the data |

Learn and Trigger are sketches because the node does not report the learned band to this page.

The page reads the values again every 5 s. Names and units of the settings are explained in the [USB interfaces](usb-schnittstellen.md#shell-commands).

<a id="plan-a-change"></a>

## Plan and write a change

1. Move a slider, select a value or type one, for example `2 h`, `99.5 %` or `3,5`. The picture follows, a dotted blue line marks the trigger now in the node. Planned values are blue. Nothing has reached the node yet.
2. Select **Review changes** at the lower edge. It lists every change, when it applies and what follows from it, such as a new learning time. The node [checks the values](xyz-setup-protocol.md#validate) without taking them.
3. A change of learning time, learning mode or recurring impacts starts the learning anew. Confirm that the machine runs normally first.
4. Select the yellow button **Write ... to the node**. Yellow stands only for this. The page sends all changes [as one](xyz-setup-protocol.md#apply): the node takes all of them or none.
5. The page reads the node again and compares every value. Only then it reports success.

| Result | Meaning |
| --- | --- |
| Written and read back | The node has every value and saved it. A value that waits for the next window or capture is named |
| Nothing was written | The node refused the change, or the request did not arrive. The text gives the reason. The plan stays on the page |
| Not confirmed | The connection ended before the answer. Connect again: the page compares the values and then says what arrived. It never sends a change twice by itself |
| In use, but not saved | The memory of the node refused the change. A restart brings the earlier values back |
| The node has other values | The reading shows something else, for example because another program changed the node as well. Check the values |

If something else changes the node while you review, the review closes and has to be opened again. A write always names the revision it was reviewed on, so the node refuses an outdated one. If a capture begins or ends during the review, the page asks the node again, because *SPI clock* and *SPI transfer* depend on it.

**Data format and data output.** They need a free data port, so they are written by a [request of their own](xyz-setup-protocol.md#connectionapply), both at once. If the plan also holds other changes, those go first and these two stay planned: review and write once more. Close every program on the data port before. Wi-Fi has to be set up beforehand with `wifi set` on the shell port, and the USB preview works only with the data output USB.

**What needs no capture.** *Data format*, *data output*, *SPI clock* and *SPI transfer* change only without a capture. Select [**Stop capture**](#start-and-stop-the-capture), write the changes, then start the capture again. The review also shows shell commands that do all steps: copy them, select **Disconnect**, paste them into a terminal on the shell port ([shell commands](usb-schnittstellen.md#shell-commands)) and connect again. They work one by one: if one is refused, the others still apply. Firmware that cannot take changes from the page gets commands for everything.

The plan stays on the page until you write it, discard it, close the page or connect another node.

## Presets

A preset is a complete set of values for one kind of machine. Open the list in the lower row under **Preset** and select **Plan this preset**, or choose one in the [first start guide](#first-start).

- The plan then holds every value in which the node differs from the preset. An earlier plan is replaced. Review and [write it](#plan-and-write-a-change) as usual.
- You can change or undo single values first. The review names them, and the node gets the preset with your values on top. It never takes a value of the preset that the review did not show.
- As shell commands a preset is one line. After undoing one of its values the page lists single commands instead, because the shell would apply the undone value for a moment.
- The node remembers the name of the preset. With own values the page shows *Changed after* and the name.
- If one value cannot be changed at the moment, for example because the sensor does not answer, nothing is planned.
- During a capture a preset with another measuring range waits as a whole for the next capture. The page says so.

## Profile files

A profile file carries the settings of one node to another one with the same sensor. The buttons are in the lower row under **Preset**.

- **Save as file** writes the transferable settings that are set in the node. Planned values are not in it.
- **Load file** fills the plan and opens the review. Nothing reaches the node before you [write it](#plan-and-write-a-change). An earlier plan is replaced. While a write is not confirmed, the page takes no file.

The page takes a file completely or not at all. It refuses a damaged file, another format version, another sensor type, a setting the node does not know and a value or unit that does not fit, and names every problem. A setting missing in the file keeps its value in the node and is named as well.

The file holds no device ID, no Wi-Fi data and no learned range. Data format, data output, start after boot, SPI and resampler belong to one node and are not in it either. The new node has to learn its own machine.

```json
{
  "format": "xyz-setup-profile",
  "formatVersion": 1,
  "sensor": "IIS3DWB",
  "preset": "machine",
  "firmware": "v0.1-test",
  "settings": {
    "range_g": { "value": 2, "unit": "g" },
    "monitor.learn_s": { "value": 3600, "unit": "s" }
  }
}
```

`preset` and `firmware` only tell where the file comes from; the page does not use them. The keys and units are those of the [setup protocol](xyz-setup-protocol.md#describe).

## Support file

For a question to somebody who is not at the node, **Show support file** under **Capture and memory** collects what the page read last. The page shows the whole file first; **Save as file** saves exactly this text. Nothing is sent anywhere.

| Content | Not in it |
| --- | --- |
| State and findings in words, as on the page | Device ID and boot ID |
| Firmware, sensor, all settings with limits and origin, presets | Wi-Fi names, passwords, network addresses |
| Saving state, errors, losses, capture, learning, last event, last 1 s window | Raw vibration and the learned band |

It also works after a lost connection, with the last values. `readAt` is the time of the reading by the clock of the computer (UTC). A reply of newer firmware may hold parts this page does not know: they are left out and named under `omitted`.

## Change the page

`tools/xyz-setup.html` is a built file. Edit its sources, then build and test:

| File | Content |
| --- | --- |
| `tools/xyz-setup.template.html` | Layout and page code |
| `tools/xyz-setup-model.js` | Session, settings with help texts, slider steps and shell commands, findings, plan, presets, files and number formats |
| `tools/xyz-setup-drawings.js` | Picture of each station |
| `tools/xyz-setup-transport.js` | USB connection and simulated node |
| `tools/xyz-live.html` | Shared styles, icons and the update function between `@shared` and `@end` markers |

```powershell
python scripts/build_xyz_setup.py
node --test tests/test_xyz_setup.mjs tests/test_xyz_setup_transport.mjs tests/test_xyz_setup_page.mjs
python -B -m unittest discover -s tests -p test_build_xyz_setup.py
```

`tests/test_xyz_setup_page.mjs` opens the built page in an installed Chrome or Edge without a window and operates it with mouse and keys, from the button to the request at a simulated shell port. Without a browser these tests are skipped; `XYZ_BROWSER` names another one. `XYZ_SHARD=1/3` runs one of three independent parts, to run them side by side. After a change of the page code, `node tests/mutate_xyz_setup_page.mjs` builds one fault after the other into a copy of the page and shows which ones no test notices. It takes one to two minutes.

Build the page again after a change of the shared styles or of `tests/fixtures/xyz_setup_v1.json`. A new setting of the firmware appears without a change of the page, under **Other settings** with its key as the name and without a shell command.
