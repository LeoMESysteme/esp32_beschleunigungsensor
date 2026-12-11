# Live view in the browser

[Project overview](../README.md) · [Quickstart](quickstart.md) · [USB interfaces](usb-schnittstellen.md) · [Event detection](firmware/ereigniserkennung.md) · [Troubleshooting](glossar-fehlersuche.md)

`tools/xyz-live.html` is a single offline web page that shows vibration data from the XIAO USB data port in `raw` mode.

| Firmware | Live view |
| --- | --- |
| Stage 2, frame format v1 | Waveform and browser plots, plus statistics and Welch spectra computed on the ESP32 |
| Stage 3, frame format v1 | Trigger details and clickable 10 kHz event waveforms |
| Stage 3 with the monitoring profile (INFO v2) | **Monitoring** and **Full rate** selectable per session |
| Baseline v2 stage A | The **Detection** panel draws the band group the device sent for every window. Not yet checked against the board ([TODO](../TODO.md)) |
| Older firmware with `XYZ1` | Use the live view from the corresponding firmware revision or flash Stage 2 or later |

## Monitoring and full rate

The switch next to **Start** chooses what the device sends in the next session.

- **Monitoring** (default) shows what the CAN Edge gateway receives: the device's 1 s statistics per axis (mean, min, max, RMS AC, peak AC, kurtosis), the **Detection** panel that shows how one channel is judged against its learned band, a trend of all channels, and the 10 kHz raw clip with pre-trigger of every event. Orientation, spectrum, waterfall and the continuous signal are hidden because the device sends no continuous raw data. The page is a bench and demonstration tool: in production the gateway forwards the same frames to Grafana.
- **Full rate** shows every sensor sample with orientation, spectrum, waterfall and the continuous signal, as before.

If the device is already running the other profile, for example the one it started when the port opened, the page stops that session and requests the chosen profile once more. Firmware without the monitoring profile always answers with full rate; the page then reports that and stays idle.

## What you see

| Panel | Shows |
| --- | --- |
| **Orientation** | A 3D board that tilts like the sensor. Drag to rotate. *Set level* treats the current pose as flat. |
| **Measurements** | Per-axis values and stream health. In monitoring these are the device's own 1 s statistics in m/s². **On-device processing** shows the XIAO's 1 s statistics windows, spectra, DSP load and the strongest frequency per axis. **Events** shows the trigger details and a list of recent events. With rhythm detection, it labels extra impacts, missing impacts and strength deviations. |
| **Spectrum** | Which frequencies are present (up to about 13 kHz), with log or linear axes |
| **Waterfall** | The spectrum over the last 20 seconds, newest on top |
| **Detection** | Monitoring only. The header shows the detector state as three steps: **Learning baseline** (with progress), **Armed** and **Event**. Pick a feature (RMS, peak, kurtosis), an axis and a span of 1 min, 10 min or 1 h. Every 1 s window of that channel is a dot; a red ring marks a window outside the band that judged it. The band is drawn per window as the device computed it: **Trigger** and **Drop trigger** (red, the tinted zones start an event), **End** and **Drop end** (dashed, the event ends once every channel is back between them) and the **Median** (grey). The learning stretch is tinted; its lines are grey and dotted because they cannot trigger yet. Beside the plot, **Spread** shows how the values in view are distributed, and labels name the current levels and the newest value. Below, two lines explain the feature and the rule with the numbers of the current band. Firmware without the baseline STATUS frame shows the values without a band |
| **All channels** | Monitoring only: the selected feature for X, Y and Z in one lane each, with the same band lines, zones and event spans, over the same span |
| **Signal** | The live waveform (full rate only) for X, Y and Z. Windows of 20 ms, 200 ms and 2 s. AC removes gravity, DC keeps it. Select an event to see its 10 kHz raw clip with pre-trigger samples before 0 s. Missing samples appear as gaps. |

## Start it

1. Use a current **Chrome, Edge or Firefox on a desktop computer**. The page uses Web Serial, which other browsers lack.
2. Double-click `tools/xyz-live.html` (or drag it into the browser).
3. Close every other program that uses the data port (recorder, GSVmulti, terminals).
4. If the device was in GSVmulti mode, enter `mode raw` on the shell port while the data port is closed.
5. Click **Connect** and select the XIAO **data port** (`MI_00`, see [recognise the ports](usb-schnittstellen.md#2-recognise-the-ports)). The firmware starts streaming when the port opens. Use **Start** to begin another session after **Stop**.

## Try a trigger without hardware

1. Click **Simulate**, select **Monitoring**, then click **Start**. With **Machine** set to **Healthy**, the demo learns from 1 s windows and arms after 2 min by default.
2. Select **Z** and **RMS** in **Detection**. After learning, the normal range and the four thresholds move with the expected load cycle.
3. Select **Phase shift** under **Measurements → Simulator**. The machine starts running a quarter of a cycle ahead, and windows outside the predicted band are marked in red. Select **Healthy** to restore the original phase.
4. Click **Impact** for a short X-axis peak event. Select its entry in **Measurements → Events** to open the 10 kHz clip. The event lists its duration and pre-trigger time.

**Measurements → Simulator** controls the demo machine:

| Control | Effect |
| --- | --- |
| **Learning** 2 min, 5 min, 10 min | Time spent learning before the trigger arms. Changing it restarts learning |
| **Margin k** 0.5, 1, 3, 6 | Extra distance beyond the two edges of the normal range, in learned spreads. The default is 3. Smaller margins move both trigger lines closer to the dotted **Normal high** and **Normal low** lines and make events more sensitive to normal variation. The change takes effect on the next window once any active event has ended |
| **Machine: Healthy** | Normal operation with a repeating load cycle |
| **Machine: Phase shift** | The load cycle runs a quarter of a cycle earlier at the same amplitude |
| **Machine: Overload** | The motor works 60 % harder and raises RMS and peak against the learned band |
| **Machine: Bearing damage** | A defect grows over 3 minutes: knocks at 7.3 Hz raise the kurtosis first, then a louder bearing tone lifts the RMS. In full rate the bearing tone at 3.2 kHz grows in the spectrum |
| **Impact** | One strong knock on X: a 100 ms peak trigger with a 2 s raw clip |
| **Stop for 5 s** | The machine stops: its RMS falls below the drop trigger, and the event is listed as a drop. It ends when the machine runs again |

The simulator estimates a cycle period from the RMS learning data. Each channel with a clear cycle gets a fitted sine and a normal range based on its differences from that sine. **Normal low** and **Normal high** move with the predicted phase. Both trigger lines use the same extra margin when the upper floor allows it and the channel can trigger on a drop. The model stays fixed after learning, including during events. Channels with no clear cycle use a fixed normal range. This load-cycle model exists only in the simulator. The firmware learns one band per channel without a phase ([event detection](firmware/ereigniserkennung.md)).

## Try a trigger with the firmware

1. On the [shell port](usb-schnittstellen.md#2-recognise-the-ports), enter `trigger on` and `trigger learn 2m` to use a two-minute learning period for this bench test.
2. Start the raw session in the browser. Keep the sensor still, and use `events` on the shell to check for `armed`.
3. Tap the sensor mount lightly. Watch **Measurements → Events** for the trigger, compare its peak with the threshold, and wait for the duration and 10 kHz sample count.

The firmware defaults to one hour of learning. The node saves the bench setting in flash, so enter `trigger learn 1h` after the test, or `preset machine` for all defaults.

## Record from the browser

If the firmware started streaming when you connected, press **Stop** first. Then press **Record** and **Start**. The browser asks where to save the file or downloads it when the session ends. The suggested name starts with `xyz-` for hardware or `xyz-demo-` for simulation. Verify the file with the `capture_xyz.py` of the same firmware revision, because older versions reject newer frames such as EVENT.

```powershell
python scripts/capture_xyz.py verify my-recording.xyz
```

**Freeze** (or the Space bar) holds the display while acquisition and recording continue.

## If it does not work

| Symptom | Fix |
| --- | --- |
| "This browser has no Web Serial" | Use Chrome, Edge or Firefox on a desktop |
| The port list is empty or the port cannot be opened | Another program holds it. Close it. See [which program may use which port](usb-schnittstellen.md#6-which-program-may-use-which-port) |
| Connected but no data | Press **Start**. Check the mode with `mode` and the sensor with `status` on the shell port |
| Raw data arrives but no events appear | Use `events` on the shell to check that monitoring is armed. A saved long learning time can keep it in `learning` for hours. Stage 2 firmware supplies raw data, statistics and spectra only |
| Many CRC errors or index gaps | Weak USB cable or hub. Use a short cable directly at the PC |
| Nothing happens with an older firmware | The page reads frame format v1 since stage 2. Flash the current firmware |
