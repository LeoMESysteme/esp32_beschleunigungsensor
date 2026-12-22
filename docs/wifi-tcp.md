# Wi-Fi station and TCP data

[Setup](setup.md) · [USB shell and frame format](usb-schnittstellen.md) · [Live viewer](live-view.md)

The node starts in USB data mode until `output tcp` is selected. The selection is saved with the other settings ([deployment profiles](firmware/einsatzprofile.md#3-saved-settings-and-band)), so a node set to TCP comes back on TCP after a restart. With no saved credentials it leaves the Wi-Fi radio off. The USB shell stays available when TCP is selected. `store forget` resets the output to USB; it does not erase the Wi-Fi credentials, which `wifi forget` does.

## Join a network

1. Open the **USB shell** with terminal local echo and session logging disabled before entering credentials.
2. Run `wifi set "Machine Room" <password>`. Use a 2.4 GHz WPA2 or WPA3 Personal network and an 8–63-character passphrase or a 64-digit hexadecimal WPA2 PSK. Quote an argument with spaces. Inside quotes, use `\"` for a literal double quote and `\\` for a literal backslash.
3. Run `wifi status` to see the connection state, current IPv4 address, signal strength, and the `iis3dwb-xxxxxx.local` name. The six hex digits come from the Wi-Fi MAC address. Use the IPv4 address directly if your computer does not resolve mDNS hostnames.

The station saves one network to flash in NVS and starts connecting as soon as the settings are saved. It reuses the saved network at boot, retries with a 1–30 s backoff after disconnects, and logs disconnect reasons and the RSSI at association to the [firmware log](usb-schnittstellen.md#5-reading-the-firmware-logs). Modem sleep is disabled while Wi-Fi runs. `wifi forget` erases the credentials and stops the station.

## Select TCP

1. Close the USB data connection. In the USB shell, set `mode monitor` for statistics and events, or `mode raw` for full-rate binary acquisition.
2. Run `output tcp` in the USB shell. Point CAN Edge at the node's mDNS name or IPv4 address, TCP port **5001**. The first client receives the usual binary frames, starting with INFO. Additional connections are closed while that client is active.
3. To return to USB, disconnect the TCP client and run `output usb` in the shell after the capture stops. You can also use the shell command `output` to check the selected transport.

TCP is a read-only live feed on the local network. It uses neither TLS nor client authentication. The connection starts a capture in the selected mode. A network or socket error ends the TCP capture, as does a frame that cannot be queued within half a second. The next connection starts a new capture with fresh indices. There is no replay, final STATUS after a disconnected socket, or simultaneous USB data feed. GSVmulti and the browser live viewer use USB. The setup page's [preview](xyz-setup-protocol.md#previewstart-and-previewstop) is refused with `tcpOutput` while the output is TCP. When the autonomous detection runs (shell `acquisition start`), a TCP client joins its capture instead of starting one and gets a [stream start](usb-schnittstellen.md#stream-start) after INFO; disconnecting leaves the capture running.

## Record over TCP

`capture_xyz.py record` accepts `tcp://host:port` in place of the data COM port. The host can be the mDNS name or the IPv4 address from `wifi status`:

```powershell
.venv\Scripts\python scripts\capture_xyz.py record tcp://iis3dwb-d98a98.local:5001 tcp.xyz --seconds 60 --shell COM15
.venv\Scripts\python scripts\capture_xyz.py verify tcp.xyz --tcp --min-seconds 60
```

- **Host name.** On the test PC, Python could not resolve `iis3dwb-d98a98.local` on 2026-12-13 (`getaddrinfo failed`), while the IPv4 address from `wifi status` worked. Use the address if the name fails.
- **No commands over TCP.** The firmware reads and discards everything a TCP client sends, so the tool sends neither `FULL`, `MONITOR` nor `STOP`. The capture starts in the profile of the shell mode (`mode raw` = full rate, `mode monitor` = monitoring) when the socket connects. Without `--profile` the tool accepts that profile; with `--profile` it stops with an error if the device started the other one.
- **`--shell COMxx`** names the USB shell port. Before connecting, the tool sends `output tcp` there and expects `ok output tcp`. After the capture, also after an error or Ctrl-C, it sends `output usb` and repeats it while the firmware answers `busy` until the capture has stopped, for up to 5 s. Without `--shell`, run `output tcp` in the shell yourself before recording and `output usb` afterwards. Close any program on the USB data port first, otherwise the shell answers `busy`.
- **End of the capture.** The tool stops when the frames cover `--seconds` of device time: RAW block times in the full profile, STATS window times in the monitoring profile. It then closes the socket and removes a frame cut off by the close, so the file ends on a frame boundary. If the node closes the socket earlier, the report says `"closed_by": "device"` and the duration check fails. A failed recording stays as `<output>.partial`.

### Verify without a final STATUS

A TCP capture has no final STATUS. `verify --tcp` accepts that and reports `"trailer": "missing (tcp)"`; the recorder verifies its own TCP files this way. Without `--tcp` a missing trailer still fails, as for every USB capture. The flag is needed because a file does not show how it was recorded, and a USB capture without its trailer must stay an error.

Without the trailer the report has no device counters: `fifo_wakeups` and `ring_high_water_blocks` are `null`, and FIFO overruns, SPI and tag errors and dropped blocks are not checked. Read them with the shell command `status` after the capture. The duration and `measured_hz` come from the RAW block times in the full profile, and from the STATS windows in the monitoring profile, where `measured_hz` is the 10 kHz index span scaled to native samples and `acquired_samples` is `null`. In the monitoring profile, `open_events` counts an event that was still open at the end and `events_with_cut_raw` the events whose event raw data the end cut off; a raw gap inside the capture still fails. `discarded_tail_bytes` counts the bytes of a cut last frame.

### Frame types and data rate

Every report, over USB and TCP, lists `frame_types`: for each frame type (`INFO`, `RAW`, `STATS`, `SPECTRUM`, `STATUS`, `EVENT`) its `frames`, `bytes` including the 7-byte envelope, and `bytes_per_s`. `total_bytes` and `bytes_per_s` cover the whole file. All rates use the report's `duration_s`. Compare a USB and a TCP capture of the same length and profile with these fields.

### Monitoring rate over USB and TCP

Measured on 2026-12-13 with `mode monitor`, a still sensor, an armed band and no event, 60 s each:

| Transport | INFO | STATS | STATUS (band groups) | Total |
| --- | ---: | ---: | ---: | ---: |
| USB (COM14) | 1 frame, 60 B | 61 frames, 115 B/s | 611 frames, 898 B/s | 61,925 B, **1,014 B/s** |
| TCP (port 5001) | 1 frame, 60 B | 62 frames, 117 B/s | 610 frames, 902 B/s | 61,968 B, **1,020 B/s** |

Both match the 1,013 B/s computed in the [data budget](firmware/detection-architecture.md#41-rates): one STATS frame of 115 bytes and one band group of 10 frames (48 + 9 × 60 bytes of payload plus 31 bytes of envelope and header each) per second. TCP adds no frames. The one-hour TCP run of 2026-12-12 received 3,660,951 bytes, 1,017 B/s, with no event either.

**The 14.1 KiB/s of 2026-12-11** under [memory](#memory) is not a property of TCP. In the monitoring profile the firmware sends no SPECTRUM and no sensor RAW frames ([data_stream.cpp](../main/data_stream.cpp), `next_frame`), and INFO only at the start and after a configuration change; the firmware of 2026-12-11 had the same rule. 14.1 KiB/s over 60 s is about 850 KiB, so about 790 KiB came on top of the 61 KiB of STATS and band groups. Only two sources can produce that much:

- **Event raw data** (RAW stream 1, 60.7 kB/s at 10 kHz XYZ): about 13 s of raw data, for example one event of about 9 s with the default 2 s before and 2 s after. A bench run with a person handling the board can trigger that easily.
- **Part of the run in the full profile** (193 KiB/s): about 4 s, for example when the session started under `mode raw` and the mode changed during the run.

That recording was not kept and its report had no per-type counts, so the two cannot be told apart afterwards. `frame_types` now shows the split in every report: event raw data appears as extra `RAW` bytes with `event_raw_samples` > 0, a full-profile stretch as `RAW` and `SPECTRUM` bytes with `samples` > 0. The monitoring link budget without events is 1.0 KiB/s.

## Hardware acceptance

- Record for one hour over TCP with the node in its target network. The monitoring profile passed on 2026-12-12; the full rate [did not pass](#stability-at-full-rate) on 2026-12-16. Check association stability and RSSI and correlate any firmware disconnects with the TCP capture.
- With matching capture settings, compare the CAN Edge reader's results for a USB capture and a TCP capture, including INFO, STATS, EVENT and RAW interpretation.
- Interrupt the network and confirm that the old TCP session closes and the next connection starts with a new INFO. Return to USB and exercise the live viewer.

## Memory

Measured on 2026-12-16 with `status` during full-rate captures over TCP, Wi-Fi connected, RSSI between −64 and −75 dBm:

| Firmware | Free internal heap | Largest block | Idle after boot | Core 1 |
| --- | --- | --- | --- | --- |
| Before (16 receive and 16 transmit buffers, Wi-Fi code in IRAM, TinyUSB 4 KB) | 103 KB | 60 KB | 130 KB | 22.1 % |
| A: static receive buffers and receive window 16 → 6 | 119 KB | 76 KB | 146 KB | 22.0 % |
| B: Wi-Fi driver code not in IRAM | 120 KB | 76 KB | 148 KB | 22.7 % |
| C: TinyUSB buffers 4096 → 2048 bytes | 119 KB | 76 KB | 146 KB | 22.1 % |
| D: static transmit buffers 16 → 8 | 116 KB | 72 KB | 144 KB | 22.1 % |
| **A to D together (current setting)** | **166 KB** | **124 KB** | 193 KB | 22.8 % |

- **The default was larger than expected.** `CONFIG_SPIRAM_TRY_ALLOCATE_WIFI_LWIP` raises the static receive buffers and the receive window from 10 and 6 to 16 and forces static transmit buffers, 16 by default. Each takes about 1.6 KB of internal RAM. The node mostly sends and receives little more than TCP acknowledgements.
- **`CONFIG_LWIP_IRAM_OPTIMIZATION`** was already off and brings nothing.
- **Cost:** the code outside IRAM takes about 64 KB more PSRAM and about 0.7 points of core 1.
- **The receive window is below the ESP-IDF recommendation.** The Kconfig help recommends at least 16 when Wi-Fi memory goes to PSRAM. If the node ever has to receive a lot, for example a firmware update over Wi-Fi, measure the settings again.
- **USB:** 120 s at full rate with 2 KB TinyUSB buffers gave no dropped block and a ring peak of 17 of 128 blocks.
- **The heap is stable.** It stayed at 166 KB with a largest block of 124 KB through one hour and 87 reconnects. There were no FIFO, SPI or tag errors in any run.
- **Earlier values (2026-12-11):** 103 KB free with a largest block of 62 KB in both profiles over TCP. Throughput was 193.4 KiB/s at full rate and 14.1 KiB/s in a monitoring-profile run. The 14.1 KiB/s contained event raw data or a full-rate stretch; without either, monitoring sends 1.0 KiB/s over TCP ([measurement](#monitoring-rate-over-usb-and-tcp)). The [optimisation catalogue](firmware/optimierungen.md#measured-starting-point-2026-12-11) has the full history.

## Stability at full rate

**The one-hour full-rate TCP run on 2026-12-16 did not pass.** The smaller buffers are not the visible cause, because the previous firmware failed the same way:

| Run on 2026-12-16 | Firmware | Aborted captures | Average throughput |
| --- | --- | --- | --- |
| 12 min | new | 6 | 181.9 KiB/s |
| 12 min | before | 2 | 193.2 KiB/s |
| 12 min | new | 0 | 196.6 KiB/s |
| 12 min | before | 0 | 196.6 KiB/s |
| 1 h | new | 87 | 156.5 KiB/s |
| 5 min | before | 25 | 41.4 KiB/s |
| 5 min | new | 1 | 193.2 KiB/s |
| 5 min | before | 0 | 196.3 KiB/s |
| 5 min | new | 4 | 171.3 KiB/s |
| 5 min | before | 19 | 80.2 KiB/s |
| 5 min | new | 21 | 66.3 KiB/s |

- **Why a capture ends:** the capture ring holds 128 blocks, about 0.3 s at full rate. A longer stall on the network drops a block, and the firmware ends the capture.
- **Two causes overlapped.** The test PC lost its Ethernet link repeatedly (29 times between 10:49 and 11:04). In the last 12 minutes of the one-hour run and in the six 5 min runs the PC side was almost free of ping losses, while pings to the node failed often. Those stalls arise between the router and the node. Whether the radio link, the access point or the node causes them is open.
- **Limit of the comparison:** the link changed more between runs than the two firmware versions differ. A small effect of the buffers is not excluded.
