# Live view in the browser

[Project overview](../README.md) · [Quickstart](quickstart.md) · [USB interfaces](usb-schnittstellen.md) · [Troubleshooting](glossar-fehlersuche.md)

`tools/xyz-live.html` is a single web page that shows the vibration data live. It needs no installation and no internet connection. It reads the binary frames (frame format v1) from the XIAO data port.

## What you see

| Panel | Shows |
| --- | --- |
| **Orientation** | A 3D board that tilts like the sensor. Drag to rotate. *Set level* treats the current pose as flat. |
| **Measurements** | Per axis: mean, AC RMS, AC peak, crest factor and the strongest frequency peak. Below that the stream health: rate, samples, CRC errors and index or sequence gaps. **On-device processing** shows what the XIAO computed itself: 1 s windows, spectra and their interval, DSP load and the strongest frequency per axis. **Events** counts the outliers the XIAO detected against its learned baseline, shows the active event and the length of the last one, and counts the 10 kHz event raw samples. The plots show only the sensor-rate stream |
| **Spectrum** | Which frequencies are present (up to about 13 kHz), with log or linear axes |
| **Waterfall** | The spectrum over the last 20 seconds, newest on top |
| **Signal** | The raw waveform for X, Y and Z. Windows of 20 ms, 200 ms and 2 s. AC removes gravity, DC keeps it. |

## Start it

1. Use a current **Chrome, Edge or Firefox on a desktop computer**. The page uses Web Serial, which other browsers lack.
2. Double-click `tools/xyz-live.html` (or drag it into the browser).
3. Close every other program that uses the data port (recorder, GSVmulti, terminals).
4. Click **Connect** and select the XIAO **data port** (`MI_00`, see [recognise the ports](usb-schnittstellen.md#2-recognise-the-ports)).
5. Click **Start**. The status lamp turns green and the panels fill with data. **Stop** ends the session.

No hardware at hand? Click **Simulate**. A badge "Simulated data" shows that the values are artificial. The simulator sends raw data only, no on-device statistics or spectra.

## Record from the browser

Press **Record** before **Start**. The browser asks where to save the file (or downloads it when the session ends, if the browser has no save dialog). The file is named `xyz-<date and time>.xyz` and uses the same format as `capture_xyz.py`, so you can check it:

```powershell
python scripts/capture_xyz.py verify my-recording.xyz
```

**Freeze** (or the Space bar) holds the display while acquisition and recording continue.

## If it does not work

| Symptom | Fix |
| --- | --- |
| "This browser has no Web Serial" | Use Chrome, Edge or Firefox on a desktop |
| The port list is empty or the port cannot be opened | Another program holds it. Close it. See [which program may use which port](usb-schnittstellen.md#6-which-program-may-use-which-port) |
| Connected but no data | Press **Start**. Check the sensor in the shell with `status` |
| Many CRC errors or index gaps | Weak USB cable or hub. Use a short cable directly at the PC |
| Nothing happens with an older firmware | The page reads frame format v1 since stage 2. Flash the current firmware |
