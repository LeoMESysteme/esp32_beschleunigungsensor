# Live view in the browser

[Project overview](../README.md) · [Quickstart](quickstart.md) · [USB interfaces](usb-schnittstellen.md) · [Event detection](firmware/ereigniserkennung.md) · [Troubleshooting](glossar-fehlersuche.md)

`tools/xyz-live.html` is one offline web page that shows the vibration data of the node while they arrive: signal, spectrum, learned band, trigger lines and events. It also replays `.xyz` recordings, and its simulator works without hardware. This page explains how to start it, what each panel shows and what to do when nothing appears.

**Status, 2026-12-26:** checked on the real board in a browser: band display, profile switch, events and shell panel ([results](validation/xyz-setup.md#pages-against-the-real-board)). The port chooser and the browser's own Web Serial were bypassed in that check, so connecting by hand is still open.

| I want to … | Go to |
| --- | --- |
| See my board | [Start it](#start-it) |
| Try it without hardware | [Simulator](#try-a-trigger-without-hardware) |
| Look at a recording | [Replay a recording](#replay-a-recording) |
| Understand a panel | [What you see](#what-you-see) |
| Fix a problem | [If it does not work](#if-it-does-not-work) |

## Start it

1. Use a current **Chrome or Edge on a desktop computer**. The page needs Web Serial, a browser function for COM ports. It tells you when your browser lacks it.
2. Double-click `tools/xyz-live.html` (or drag it into the browser).
   **Expected result:** the page opens without internet and shows no data yet.
3. Close every other program that uses the data port (recorder, GSVmulti, terminals).
4. If the device was in GSVmulti mode, enter `mode raw` on the shell port while the data port is closed.
5. Click **Connect** and select the XIAO **data port** (`MI_00`, see [recognise the ports](usb-schnittstellen.md#2-recognise-the-ports)). The list shows only devices from Espressif. The firmware starts streaming when the port opens.

   **Expected result:** within a second the values move. **Profile** in the header shows **Full rate**, unless you set `mode monitor` on the shell before.
6. To see the learned band and its trigger lines in detail, click **Switch to monitoring**.
7. End with **Stop** before you unplug. **Start** begins another session.

## Monitoring and full rate

The node knows two profiles. **Profile** in the header shows the one that the device reported in its INFO frame, never a guess.

| | Monitoring | Full rate |
| --- | --- | --- |
| **What arrives** | Statistics per 1 s window, the learned band, events with their 10 kHz raw clip | All of that, plus every sensor sample and the spectra |
| **Panels only here** | All channels | Orientation, Spectrum, Waterfall, the live waveform |
| **Data rate** | About 1 kB/s | About 201 kB/s |

- **When you connect,** the firmware starts at once with the profile that is set on the shell, by default full rate (`mode raw`). The page cannot choose it at this moment.
- **The list beside Profile** (*Start in monitoring*, *Start in full rate*) counts for **Start**, that is for a new session after **Stop**.
- **During a session** click **Switch to monitoring** or **Switch to full rate**. The page sends `STOP`, waits for the final STATUS, requests the other profile and confirms the switch only when the new INFO frame reports it. The switch ends a recording that is running.
- **To start in monitoring every time,** type `mode monitor` on the shell while the data port is closed.

The page is a bench and demonstration tool. For operation the gateway is planned to pass the same frames on to dashboards.

## What you see

The page reads the profile from the INFO frame and shows only panels that have data in it.

| Panel | Shows |
| --- | --- |
| **Orientation** | Full rate only. A 3D board that tilts like the sensor. Drag to rotate. *Set level* treats the current pose as flat. |
| **Live signal**, **Device measurements** | Per-axis values with X, Y and Z as columns, and stream health. The device's own 1 s statistics in m/s² appear in both profiles. An RMS, peak or kurtosis value outside its end lines turns orange, past a trigger red, with an arrow for above or below; the verdict is the device's own. Click such a value to [find its window in the plots](#explanations-and-linked-plots). **On-device processing** shows the XIAO's 1 s statistics windows, spectra, DSP load and the strongest frequency per axis |
| **Detector state** | From the latest band header: phase, learning mode (continuous or fixed), whether the band was learned since start or restored from flash, learned windows of the learning time, set size against the horizon, k, quantile, floors, drop triggers, rhythm mode and holding. **Late updates** come from the shell. The heading names the source of most values; a value from elsewhere names its own (*stream* or *shell*) |
| **Node settings and health** | Read from the shell port (see below): firmware version, preset, output USB or TCP, Wi-Fi, core 1 load, free memory, highest fill of the sensor FIFO and of the ring buffer, error counters (FIFO, SPI, tag, dropped), raw clip pre/post/max, whether settings are saved, whether the band was restored or learned, problems of the flash store, events since boot and sensor state. In a replay it shows what the stream carries: errors from the final STATUS, DSP load from STATS and the profile from INFO |
| **Spectrum** | Full rate only. Which frequencies are present (up to about 13 kHz), computed in the browser from the raw samples (FFT over 8,192 samples, Hann window). **Lin f/Log f** and **Log/Lin** switch the axes, **Average** smooths, **\|XYZ\|** shows the length of the vector. The spectra of the device are only counted, and their strongest frequency is shown |
| **Waterfall** | Full rate only. The spectrum over the last 20 seconds, newest on top |
| **Detection** | Both profiles, as soon as the device has sent a band. The header shows the detector state as three steps: **Learning baseline** (with progress), **Armed** and **Event**. Pick a feature (RMS, peak, kurtosis), an axis and a span of 1 min, 10 min or 1 h. Every 1 s window of that channel is a dot, at 1 h only a line is drawn. A red ring marks a window beyond **Trigger** or **Drop trigger**. The band is drawn per window as the device computed it: **Trigger** and **Drop trigger** (red, the tinted zones start an event), **End** and **Drop end** (dashed, the event ends once every channel is back between them) the edges of the learned normal range **Normal high** and **Normal low** (dotted) and the **Median** (grey). The learning stretch is tinted; its lines are grey and dotted because they cannot trigger yet. Beside the plot, **Spread** shows how the values in view are distributed, and labels name the current levels and the newest value. Below, two lines explain the feature and the rule with the numbers of the current band. Firmware without the baseline STATUS frame shows the values without a band |
| **Trigger lines per channel** | One row per channel (X, Y, Z × RMS, peak, kurtosis) and one cell per 1 s window, coloured by the verdict the device sent: above the trigger, below the drop trigger, outside the end lines only, learned into the set, or ignored. Event spans run across the top with their number; a 100 ms fast-path start is marked at its exact time. Hover over a cell for the value and the lines. Click it to keep that card, show the channel in **Detection** and, for a window of an event, open the raw data in **Signal** |
| **All channels** | Monitoring only. The selected feature for X, Y and Z in one lane each, with the same band lines, zones and event spans, over the same span |
| **Events** | One row per event, newest first, the last 100: start time, channel, reason (above trigger, below drop trigger, rhythm), path (100 ms fast path or 1 s window), value against threshold, duration, why it ended and the raw clip (pre, post, samples). Select a row to see its raw data in **Signal** |
| **Signal** | The live waveform (full rate only) for X, Y and Z. Windows of 20 ms, 200 ms and 2 s. AC removes gravity, DC keeps it. Select an event to see its 10 kHz raw clip: the pre-trigger part is shaded, the trigger instant is a line at 0 s and the post time before the end is marked. For peak events the window threshold is drawn on the triggering axis. Missing samples of a clip appear as gaps. **Back to live signal** returns from a clip. |

### Explanations and linked plots

- **Info icons.** The small *i* beside a heading or label explains the value and, where there is one, the expected range. Hover to read it, click to keep it open. The card closes with its **x**, with Esc or with a click elsewhere.
- **Windows.** Hovering over **Detection**, **Trigger lines per channel** or **All channels** shows a card for that 1 s window and marks the same window in all three plots. A click pins the card and the mark. If the window belongs to an event, **Signal** opens its raw data; the button in the card scrolls there. With the keyboard, focus the matrix: up and down choose the channel, Enter pins the newest window, left and right step through the windows.
- **Marked values.** Hovering over an orange or red value in **Device measurements** switches **Detection** to that channel and rings the window. The plots return to the previous channel afterwards; a click keeps the mark. Changing the time span does not clear it.
- **Automatic zoom.** The value axes of **Detection** and **All channels** frame the values in view, so they usually do not start at zero. Band lines are included when they are close. A trigger line further away is named at the edge with an arrow and its value. The axis widens as soon as a value leaves the frame. **Signal** scales each axis to its own signal.

- **Zoom.** **Reset view** or a double click returns to the full view.

### Load and memory at a glance

Under **Health**, a small bar shows how much is used and a notch marks where the warning starts. Normal values stay black. A value that needs attention turns orange with a triangle or red with an octagon, its row is tinted, and the heading counts them. *All normal* appears only while the shell is connected. CRC errors and index gaps turn red too, but the heading does not count them. In full rate the received rate turns orange when it is more than 5 % below the sensor rate for longer than 4 s.

| Value | Orange | Red |
| --- | --- | --- |
| **Core 1**, **DSP load** | from 70 % | from 90 % |
| **Internal RAM**, free | up to 80 KB | up to 40 KB |
| **Internal RAM**, largest block | up to 40 KB | up to 20 KB |
| **PSRAM**, free | up to 1,024 KB | up to 256 KB |
| **Ring buffer**, peak | from 50 % of the blocks | from 90 % |
| **Errors**, dropped event frames | – | any |
| **Late updates** | any | – |
| **Wi-Fi**, **Sensor** | – | Wi-Fi failed, sensor unavailable |

These are display limits of the page (`LIMITS` in `tools/xyz-live.html`), chosen with room above the [bench results](firmware/ressourcen-und-optimierung.md#bench-results); the firmware does not know them. The RAM bars relate the free memory to the chip's 512 KB SRAM and the board's 8 MB PSRAM, so code and static data count as used.

## Shell port

**Connect shell** opens the second XIAO port (`MI_02`, see [recognise the ports](usb-schnittstellen.md#2-recognise-the-ports)) beside the data port. The page only reads: it sends `status`, `trigger`, `store`, `wifi status`, `preset` and `output` when you press **Refresh** and every 5 s or 15 s (**Off** stops it). It never sends settings, `download`, `mode` or `wifi set`; change settings in a terminal. Replies are read up to the `iis3dwb> ` prompt, with or without the echo of the typed command. If the greeting and prompt do not appear within 2 s, the page says that this is not the shell port. **Last reply** shows the raw text. With the simulator, **Connect simulated shell** answers with template text.

## Replay a recording

**Open recording** plays an `.xyz` file (from **Record** or `capture_xyz.py record`) through the same parser as live data. The strip below the header has **Play**/**Pause**, the speed (1×, 10×, 60×, Max), a position bar to seek, **Restart** and **Close recording**. Timing follows the frame timestamps. Recordings from firmware without the band group show values without thresholds. A file without a final STATUS, normal for TCP captures, ends with a note. **Open recording** is off while a port is connected. For tests, `xyz-live.html?replay=<url>&speed=max` loads a recording from a local web server (`speed` 1, 10, 60 or max, default 10), and `xyz-live.html#demo` opens the simulator.

## Try a trigger without hardware

1. Click **Simulate**, select **Monitoring**, then click **Start**. With **Machine** set to **Healthy**, the demo learns from 1 s windows and arms after 2 min by default.
2. Select **Z** and **RMS** in **Detection**. After learning, the normal range and the four thresholds move with the expected load cycle.
3. Select **Phase shift** under **Simulator**. The machine starts running a quarter of a cycle ahead, and windows outside the predicted band are marked in red. Select **Healthy** to restore the original phase.
4. Click **Impact** for a short X-axis peak event. Select its row in **Events** to open the 10 kHz clip. The event lists its duration and pre-trigger time.

**Simulator** controls the demo machine. **Learning** and **Margin k** act only in monitoring.

| Control | Effect |
| --- | --- |
| **Learning** 2 min, 5 min, 10 min | Time spent learning before the trigger arms. Changing it restarts learning |
| **Margin k** 0.5, 1, 3, 6 | Extra distance beyond the two edges of the normal range, in learned spreads. The default is 3. Smaller margins move both trigger lines closer to the dotted **Normal high** and **Normal low** lines and make events more sensitive to normal variation. The change takes effect on the next window once any active event has ended |
| **Machine: Healthy** | Normal operation with a repeating load cycle |
| **Machine: Phase shift** | The load cycle runs a quarter of a cycle earlier at the same amplitude |
| **Machine: Overload** | The motor works 60 % harder and raises RMS and peak against the learned band |
| **Machine: Bearing damage** | A defect grows over 3 minutes: knocks at 7.3 Hz raise the kurtosis first, then a louder bearing tone lifts the RMS. In full rate the bearing tone at 3.2 kHz grows in the spectrum |
| **Impact** | One strong knock on X: a 100 ms peak trigger with a raw clip of up to 4 s, 2 s before and 2 s after |
| **Stop for 5 s** | The machine stops: its RMS falls below the drop trigger, and the event is listed as a drop. It ends when the machine runs again |

The simulator estimates a cycle period from the RMS learning data. Each channel with a clear cycle gets a fitted sine and a normal range based on its differences from that sine. **Normal low** and **Normal high** move with the predicted phase. Both trigger lines use the same extra margin when the upper floor allows it and the channel can trigger on a drop. The model stays fixed after learning, including during events. Channels with no clear cycle use a fixed normal range. This load-cycle model exists only in the simulator and is a demonstration: on computed machines whose period and level wander a little, it gave [hundreds of false events per day](research/load-cycle-model.md#results). The firmware learns one band per channel without a phase ([event detection](firmware/ereigniserkennung.md)).

## Try a trigger with the firmware

1. On the [shell port](usb-schnittstellen.md#2-recognise-the-ports), enter `trigger on` and `trigger learn 2m` to use a two-minute learning period for this bench test.
2. Start the raw session in the browser. Keep the sensor still, and use `events` on the shell to check for `armed`.
3. Tap the sensor mount lightly. Watch **Trigger lines per channel** and **Events** for the trigger, compare its peak with the threshold, and wait for the duration and 10 kHz sample count.

The firmware defaults to one hour of learning. The node saves the bench setting in flash, so enter `trigger learn 1h` after the test, or `preset machine` for the default range, trigger, learning and spectrum settings.

## Record from the browser

1. If the firmware started streaming when you connected, press **Stop**.
2. Press **Record**, then **Start**. The browser asks where to save the file, or downloads it when the session ends. The suggested name starts with `xyz-` for hardware or `xyz-demo-` for simulation.
3. End with **Stop**, not with **Disconnect**. Only then does the file end with the final STATUS, which the check needs. Switching the profile also ends the recording.
4. Verify the file with the `capture_xyz.py` of the same firmware revision, because older versions reject newer frames such as EVENT:

   ```powershell
   python scripts/capture_xyz.py verify my-recording.xyz
   ```

   **Expected result:** a report in JSON format and no error line.

**Record** stays switched on, so the next **Start** records again.

## Keys

| Key | Where | Effect |
| --- | --- | --- |
| Space | Full rate | **Hold**: freezes spectrum, waterfall, orientation, waveform and the live values. Recording goes on |
| Esc | Everywhere | Closes an open card |
| Up, Down | Trigger lines per channel | Choose the channel |
| Enter, Left, Right | Trigger lines per channel | Pin the newest window, step through the windows |
| Up, Down, Enter | Events | Choose an event and open its raw data |

## If it does not work

| Symptom | Cause and fix |
| --- | --- |
| `This browser has no Web Serial…` | Use Chrome or Edge on a desktop computer |
| The port list is empty | No XIAO found: charge-only cable, no USB, or the board is off. The list shows only Espressif devices |
| `No port chosen…` | The selection was closed. Click **Connect** again |
| `Could not open the port: … Close other programs using it.` | Recorder, GSVmulti, a terminal or a second tab holds the port. See [which program may use which port](usb-schnittstellen.md#6-which-program-may-use-which-port) |
| `This is the XIAO's status port. Disconnect and choose the other XIAO port.` | You chose the shell port. Take the other one |
| `No data after START. Check the data port, raw mode and the sensor wiring.` | On the shell: `mode raw`, `output usb`, `status`. With `output tcp` the USB data port stays silent |
| `ESP32 reported: …` | The node refused or ended the session. Search the text in the [troubleshooting tables](glossar-fehlersuche.md#recording-and-verification) |
| `The device did not start Monitoring. Older firmware has full rate only.` | Flash the current firmware |
| `Device did not confirm the switch` | Press **Stop**, then **Start**. With older firmware choose *Start in full rate* |
| `Connection lost: … Reconnect the XIAO.` | Cable pulled or board restarted. Connect again |
| `Session ended with device errors. See the device report.` | One of the four counters is not 0. See [Start with `status`](glossar-fehlersuche.md#start-with-status) |
| `… holds no valid frames…` | The opened file is not a recording in frame format v1 |
| Shell panel: `This is not the shell port. Pick the other XIAO port (MI_02).` | You chose the data port for the shell |
| Shell panel: `No reply to "…" within 3 s` | Press **Refresh**. If it stays, disconnect the shell and connect it again |
| `Triggers are off (shell: trigger on)` | Type `trigger on` on the shell |
| Data arrive, but no events | The detector is still learning, one hour by default. See [Events and learning](glossar-fehlersuche.md#events-and-learning) |
| Many CRC errors or index gaps | Weak USB cable or hub. Use a short cable directly at the PC |
| Nothing happens with an older firmware | The page reads frame format v1. Flash the current firmware |

### Firmware versions

| Firmware | Live view |
| --- | --- |
| Baseline v2 stage A (current) | Everything on this page |
| Stage 3 with the monitoring profile (INFO v2) | Both profiles. Without the band group the page shows values without a band |
| Stage 3, frame format v1 | Full rate with trigger details and 10 kHz event waveforms |
| Stage 2, frame format v1 | Waveform and browser plots, statistics and spectra of the device, no events |
| Older firmware with `XYZ1` | Use the live view of the same revision, or flash the current firmware |

## Related pages

- [Event detection](firmware/ereigniserkennung.md): what band, trigger and end line mean
- [USB interfaces](usb-schnittstellen.md): the frames behind this page
- [Diagnosis demo](diagnosis-demo.md): the planned bearing diagnosis with a 3D bearing
