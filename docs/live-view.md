# Live view in the browser

[Project overview](../README.md) · [Quickstart](quickstart.md) · [USB interfaces](usb-schnittstellen.md) · [Troubleshooting](glossar-fehlersuche.md)

`tools/xyz-live.html` is a single offline web page that shows vibration data from the XIAO USB data port in `raw` mode.

| Firmware | Live view |
| --- | --- |
| Stage 2, frame format v1 | Waveform and browser plots, plus statistics and Welch spectra computed on the ESP32 |
| Stage 3, frame format v1 | Trigger details and clickable 10 kHz event waveforms |
| Older firmware with `XYZ1` | Use the live view from the corresponding firmware revision or flash Stage 2 or later |

## What you see

| Panel | Shows |
| --- | --- |
| **Orientation** | A 3D board that tilts like the sensor. Drag to rotate. *Set level* treats the current pose as flat. |
| **Measurements** | Per-axis values and stream health. **On-device processing** shows the XIAO's 1 s statistics windows, spectra, DSP load and the strongest frequency per axis. **Events** shows the trigger details and a list of recent events. With rhythm detection, it labels extra impacts, missing impacts and strength deviations. |
| **Spectrum** | Which frequencies are present (up to about 13 kHz), with log or linear axes |
| **Waterfall** | The spectrum over the last 20 seconds, newest on top |
| **Signal** | The live waveform for X, Y and Z. Windows of 20 ms, 200 ms and 2 s. AC removes gravity, DC keeps it. Select an event to see its 10 kHz raw clip with pre-trigger samples before 0 s. Missing samples appear as gaps. |

## Start it

1. Use a current **Chrome, Edge or Firefox on a desktop computer**. The page uses Web Serial, which other browsers lack.
2. Double-click `tools/xyz-live.html` (or drag it into the browser).
3. Close every other program that uses the data port (recorder, GSVmulti, terminals).
4. If the device was in GSVmulti mode, enter `mode raw` on the shell port while the data port is closed.
5. Click **Connect** and select the XIAO **data port** (`MI_00`, see [recognise the ports](usb-schnittstellen.md#2-recognise-the-ports)). The firmware starts streaming when the port opens. Use **Start** to begin another session after **Stop**.

## Try a trigger without hardware

1. Click **Simulate**, then **Start**. The **Simulated data** badge identifies the demo. Its example baseline is ready immediately.
2. Let it run for at least 2 s to fill the pre-trigger window. Click **Simulate impact** in **Measurements → Events**.
3. **Active #1** shows the synthetic X-axis peak crossing its trigger threshold. The 10 kHz sample count starts with the pre-trigger data and grows as the event continues.
4. After about 2 s, **Last #1** shows the event duration and pre-trigger time. With a full pre-trigger window, this first demo event sends 40,000 samples at 10 kHz.
5. Select **#1 X peak** to open its clip in the Signal panel. Select **Back to live signal** to return to the continuous waveform.

The demo generates example event frames and waveforms. Use a connected sensor to see live statistics and Welch spectra, and Stage 3 firmware to see a trigger against its learned baseline.

## Try a trigger with Stage 3 firmware

1. On the [shell port](usb-schnittstellen.md#2-recognise-the-ports), enter `trigger on` and `trigger learn 120` to use a two-minute learning period for this bench test.
2. Start the raw session in the browser. Keep the sensor still, and use `events` on the shell to check for `armed`.
3. Tap the sensor mount lightly. Watch **Measurements → Events** for the trigger, compare its peak with the threshold, and wait for the duration and 10 kHz sample count.

The firmware defaults to one hour of learning. `trigger learn 3600` restores that setting after the bench test.

## Record from the browser

If the firmware started streaming when you connected, press **Stop** first. Then press **Record** and **Start**. The browser asks where to save the file or downloads it when the session ends. The suggested name starts with `xyz-` for hardware or `xyz-demo-` for simulation. To verify a file containing EVENT frames, use the Stage 3 version of `capture_xyz.py`.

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
| Raw data arrives but no events appear | With Stage 3, use `events` on the shell to check that monitoring is armed. Stage 2 supplies raw data, statistics and spectra |
| Many CRC errors or index gaps | Weak USB cable or hub. Use a short cable directly at the PC |
| Nothing happens with an older firmware | The page reads frame format v1 since stage 2. Flash the current firmware |
