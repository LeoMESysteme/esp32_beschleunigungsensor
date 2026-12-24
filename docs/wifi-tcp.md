# Wi-Fi station and TCP data

[Project overview](../README.md) · [Setup](setup.md) · [USB shell and frame format](usb-schnittstellen.md) · [Configuration](config.md) · [Live viewer](live-view.md) · [CAN Edge plan](superpowers/plans/2026-12-04-sensor-node-latency-and-can-edge.md)

The node can send its measurements over Wi-Fi instead of USB. It joins your network as a station and offers one TCP connection on port **5001** with the same binary frames as the USB data port. This page shows how to connect it, how it behaves when the link fails, what is protected and what was measured.

**Status 2026-12-24:** the monitoring profile passed a one-hour run over TCP on 2026-12-12. At full rate the one-hour run of 2026-12-16 [broke off 87 times](#stability-at-full-rate). Since 2026-12-24 the node bridges stalls of up to about 4 s, and a one-hour run at full rate passed without a loss on a good link. For complete full-rate recordings use USB.

| Question | Answer |
| --- | --- |
| Which networks? | 2.4 GHz, WPA2 or WPA3 Personal, address by DHCP |
| Which address? | `iis3dwb-xxxxxx.local` or the IPv4 address from `wifi status`, TCP port 5001 |
| How many clients? | One. Others are closed at once while it is connected |
| How much data? | 1.0 kB/s in monitoring without events, 201 kB/s at full rate ([with events](usb-schnittstellen.md#4-the-data-port)) |
| Can the client send commands? | No. Settings go through the USB shell only |
| What is saved? | Network, password and the output `tcp`. The node comes back on TCP after a restart |

## Join a network

1. Open the [USB shell](usb-schnittstellen.md#3-open-the-shell). Turn off session logging in the terminal, because you will type a password. The shell echoes it as `*`.
2. Type `wifi set "Machine Room" <password>`. **Expected reply:** `ok wifi credentials saved`.
3. Wait a few seconds and type `wifi status`. **Expected reply:** `wifi connected iis3dwb-xxxxxx.local (<address>), RSSI -65 dBm, TCP port 5001`.
4. Note the name and the address. The six hex digits come from the Wi-Fi MAC address, so the name stays the same.

**Name and password.** The name has 1 to 32 characters. The password has 8 to 63 printable ASCII characters, or 64 hexadecimal digits for a WPA2 key. Put an argument with spaces in double quotes. Inside quotes write `\"` for a double quote and `\\` for a backslash.

| Reply of `wifi status` | Meaning | What to do |
| --- | --- | --- |
| `wifi disabled` | No network saved, the radio is off | `wifi set` |
| `wifi connecting` | The node searches, or waits for the next try | Check name, password and distance. The [firmware log](usb-schnittstellen.md#5-reading-the-firmware-logs) shows the reason of every disconnect |
| `wifi connected …` | Ready for TCP | Compare the signal with the measurements on this page, which were made between −64 and −75 dBm |
| `error Wi-Fi station setup failed` | The driver or the saved record failed | Restart, then `wifi set` again |

`wifi forget` erases network and password and stops the radio. `store forget` does not touch them.

```mermaid
stateDiagram-v2
    direction LR
    [*] --> disabled: no network saved
    [*] --> connecting: network saved
    disabled --> connecting: wifi set
    connecting --> connected: address from DHCP
    connected --> connecting: link or address lost
    connecting --> connecting: retry after 1, 2, 4, 8, 16, then every 30 s
    connected --> disabled: wifi forget
    connecting --> disabled: wifi forget
```

The node picks the strongest access point with the saved name. It never gives up: the wait between two tries grows from 1 s to 30 s and starts again at 1 s after a connection. Modem sleep is off, so the radio draws its full current all the time ([power saving](firmware/energiesparmodus-und-sleep.md)).

## Select TCP

1. Close every program that uses the USB data port.
2. In the USB shell choose what a connection starts: `mode monitor` for statistics and events, `mode raw` for the full rate.
3. Type `output tcp`. **Expected reply:** `ok output tcp`.
4. Connect the client to port **5001**. **Expected result:** the first frame is INFO. It comes after the usual wait of 350 ms.

To return to USB, disconnect the client and type `output usb`. While the capture still stops, the shell answers `busy …`: repeat the command. `output` alone shows the present choice. GSVmulti and the browser live view work over USB only.

**What a connection does:**

```mermaid
stateDiagram-v2
    direction LR
    waiting: Port open, no client
    running: Capture runs
    ended: Connected, no data
    [*] --> waiting: output tcp and Wi-Fi connected
    waiting --> running: client connects, INFO first
    running --> waiting: client closes, link lost or frame stuck for 4 s
    running --> ended: sensor error or full ring, final STATUS
    ended --> waiting: client closes
    waiting --> [*]: output usb
```

- **Every connection is a new session**, unless the autonomous detection runs (below). Sequence and sample index start at 0. There is no replay of what was missed.
- **No measurement without a client**, unless `acquisition start` was given. The capture starts with the connection and ends with it. The node does not learn or trigger while nobody is connected.
- **Running autonomous detection:** after `acquisition start` a client joins the running capture instead of starting one and gets a [stream start](usb-schnittstellen.md#stream-start) after INFO. Disconnecting leaves the capture running.
- **The setup page's [preview](xyz-setup-protocol.md#previewstart-and-previewstop)** is refused with `tcpOutput` while the output is TCP.
- **After a final STATUS reconnect.** When a capture ends by itself, for example because the ring is full, the socket stays open but nothing follows. The client cannot send `START` over TCP.
- **A dead client is found** after about 19 s without an answer (TCP keepalive: 10 s idle, then three probes 3 s apart), or earlier when a frame is stuck for 4 s. Then the port is free again.
- A client may close its sending side and keep reading. The node closes such a socket after 5 s without data to send.

### Run without a PC at the node

The node needs a PC only once, to set it up. After that a USB power supply is enough. *The parts were tested on the bench, a long run on a power supply was not.*

1. [Join the network](#join-a-network) over the USB shell.
2. Type `mode monitor`, then `output tcp`. **Expected replies:** `ok mode monitor` and `ok output tcp`.
3. Type `store`. **Expected reply:** the first line shows `Settings saved`.
4. Move the USB cable to the power supply. The node joins the network and offers port 5001 again, now and after every restart.
5. Connect the client. **Expected result:** INFO arrives first, with the monitoring profile.

It still **measures, learns and triggers only while a client is connected**, unless the autonomous detection runs (`acquisition start`, at every boot with `acquisition autostart on`). The CAN Edge gateway is planned as this client; until then use the [recorder](#record-over-tcp). To change a setting, connect a PC to the USB shell again.

### Several nodes

Each node has its own name `iis3dwb-xxxxxx.local`, so several of them can work in one network. A client connects to each one separately. The data does not contain which node sent it: put the six digits into the file name. On USB you find the same digits in the [port list](usb-schnittstellen.md#2-recognise-the-ports). *Not tried with two nodes at once.*

### Security

> [!WARNING] Only for a trusted network
> The TCP feed has neither encryption nor a login. Everyone who can reach the node on the network can read the measurements.

- **Reading only.** The node discards everything a client sends. Settings, credentials and firmware cannot be changed over the network.
- **One slot.** Whoever connects first occupies the only connection and keeps the gateway out. Put the node into a separate network segment or let the firewall allow only the gateway to reach port 5001.
- **Wi-Fi** is protected by WPA2 or WPA3. The node refuses open and WEP networks.
- **The password** lies [unencrypted in flash](config.md#runtime-settings). It does not appear in the shell or the log.
- **mDNS** announces the name of the node to everyone in the local network.

## Record over TCP

`capture_xyz.py record` accepts `tcp://host:port` in place of the data COM port. The host can be the mDNS name or the IPv4 address from `wifi status`. The commands use the project environment `.venv`, which you create once ([setup](setup.md#check-that-it-works)):

```powershell
.venv\Scripts\python scripts\capture_xyz.py record tcp://iis3dwb-d98a98.local:5001 tcp.xyz --seconds 60 --shell COM15
.venv\Scripts\python scripts\capture_xyz.py verify tcp.xyz --tcp --min-seconds 60
```

- **Host name.** On the test PC, Python could not resolve `iis3dwb-d98a98.local` on 2026-12-13 (`getaddrinfo failed`), while the IPv4 address from `wifi status` worked. Use the address if the name fails.
- **No commands over TCP.** The firmware reads and discards everything a TCP client sends, so the tool sends neither `FULL`, `MONITOR` nor `STOP`. Without `--profile` the tool accepts that profile; with `--profile` it stops with an error if the device started the other one.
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

<details>
<summary>Why an earlier run on 2026-12-11 showed 14.1 KiB/s</summary>

The 14.1 KiB/s under [memory](#memory) are not a property of TCP. In the monitoring profile the firmware sends no SPECTRUM and no sensor RAW frames ([data_stream.cpp](../main/data_stream.cpp), `next_frame`), and INFO only at the start and after a configuration change; the firmware of 2026-12-11 had the same rule. 14.1 KiB/s over 60 s is about 850 KiB, so about 790 KiB came on top of the 61 KiB of STATS and band groups. Only two sources can produce that much:

- **Event raw data** (RAW stream 1, 60.7 kB/s at 10 kHz XYZ in full frames): about 13 s of raw data, for example one event of about 9 s with the default 2 s before and 2 s after. A bench run with a person handling the board can trigger that easily.
- **Part of the run in the full profile** (193 KiB/s): about 4 s, for example when the session started under `mode raw` and the mode changed during the run.

That recording was not kept and its report had no per-type counts, so the two cannot be told apart afterwards. `frame_types` now shows the split in every report: event raw data appears as extra `RAW` bytes with `event_raw_samples` > 0, a full-profile stretch as `RAW` and `SPECTRUM` bytes with `samples` > 0.

</details>

Plan the link for 1.0 kB/s without events, plus 60 to 75 kB/s while an event runs ([data rate with events](usb-schnittstellen.md#4-the-data-port)).

## Hardware acceptance

**Status 2026-12-24:** the monitoring hour passed on 2026-12-12, the full rate did not on 2026-12-16, the comparison with CAN Edge is open. The steps:

- Record for one hour over TCP with the node in its target network ([result at full rate](#stability-at-full-rate)). Check association stability and RSSI and correlate any firmware disconnects with the TCP capture.
- With matching capture settings, compare the CAN Edge reader's results for a USB capture and a TCP capture, including INFO, STATS, EVENT and RAW interpretation.
- Interrupt the network and confirm that the old TCP session closes and the next connection starts with a new INFO. Return to USB and exercise the live viewer.

## Memory

This table is the reason for the Wi-Fi and USB buffer sizes in [`sdkconfig.defaults`](config.md#the-settings-in-sdkconfigdefaults). The full rate over TCP leaves 166 KB of internal RAM free.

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

**Since 2026-12-24 the node bridges a stall of up to about 4 s.** The capture ring holds 2048 blocks (4.9 s) instead of 128 (0.3 s), and a frame may wait 4 s instead of 0.5 s before the node closes the connection.

**The one-hour run passed on 2026-12-24** (firmware `97cbdb4`, RSSI -62 dBm): one capture, 96,568,000 samples, no loss, no FIFO, SPI or tag error, no lost link and no send timeout. The longest gap between two pieces of data at the PC was 382 ms, the longest wait of a frame on the node 81 ms. The ring filled to 36 of 2048 blocks, so the link was good for the whole hour and the small ring would have been enough. The run shows that the node streams for an hour. That the larger ring helps on a bad link is shown only by the pauses below.

Measured on 2026-12-24 at RSSI -62 dBm. The receiver stopped reading on purpose ([`check_tcp.py`](../scripts/check_tcp.py)), every frame was checked:

| Pause of the receiver | 128 blocks (`57f96ec`) | 2048 blocks (`61005f5`) |
| --- | --- | --- |
| 0.2 s | no loss | not tried |
| 1 s | capture ended, `dropped 1` | no loss |
| 2 s, 3 s, 3.7 s | not tried | no loss, ring peak 1,389 blocks |
| 3 s, three-axis [bearing diagnosis](firmware/bearing-core.md) beside it | not tried | no loss, ring peak 1,095 blocks |
| 4.8 s | not tried | connection closed after 4.0 s, 1 send timeout counted |
| None, 5 min | one capture ended after 115 s, `dropped 1` | no loss, but the link never stalled for longer than 52 ms in this run |

A pause of the receiver is not the same as lost radio packets: TCP repeats a lost packet after growing waits, so after a loss of 2 to 4 s the next try can come too late for the 4 s limit. This case was not tested.

### Runs before the larger ring

**The one-hour full-rate TCP run on 2026-12-16 did not pass.** The smaller buffers are not the visible cause, because the previous firmware failed the same way.

![Throughput and aborted captures of the eleven full-rate TCP runs](assets/interfaces/tcp-stability.svg)

*Measured. Runs without an abort reach the full rate of the sensor.*

The runs in test order:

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

- **Why a capture ended:** the capture ring held 128 blocks, about 0.3 s at full rate. A longer stall on the network drops a block, and the firmware ends the capture.
- **Two causes overlapped.** The test PC lost its Ethernet link repeatedly (29 times between 10:49 and 11:04). In the last 12 minutes of the one-hour run and in the six 5 min runs the PC side was almost free of ping losses, while pings to the node failed often. Those stalls arise between the router and the node. Whether the radio link, the access point or the node causes them is open.
- **Limit of the comparison:** the link changed more between runs than the two firmware versions differ. A small effect of the buffers is not excluded.

**Still open** in the [backlog](../TODO.md): a run on a link that really loses packets. The [counters of `wifi status`](#find-the-cause-of-an-interruption) then separate radio, access point and receiver.

## Find the cause of an interruption

`wifi status` counts since the last restart what happened on the way. Read it before and after a recording and compare.

```text
wifi connected iis3dwb-1a2b3c.local (192.0.2.17), RSSI -65 dBm, TCP port 5001
  Since boot: 1 links lost (reason 200), 2 failed tries (reason 201), 1 beacon timeouts
  TCP: 3 clients, 0 send timeouts, longest wait 412 ms
```

| What went up | Where the fault lies |
| --- | --- |
| `beacon timeouts`, `links lost` with reason 200 | Radio link or access point: the node no longer heard it |
| `links lost` with another reason | The access point ended the connection, see the [reason](glossar-fehlersuche.md#wi-fi-and-tcp) |
| `failed tries` with reason 201 | The access point was not found, for example during its restart |
| Only `send timeouts` | The Wi-Fi connection stayed up, but data did not get through for 4 s: a weak or disturbed radio link, the access point, the network or the PC |
| None, and `dropped 1` in `status` | Link or receiver were too slow on average, so the ring filled up although every single frame still left within 4 s |

`longest wait` is the longest time a single frame waited, for the present or last client. `clients` counts accepted connections.

A lost Wi-Fi link always ends the TCP connection. The ring only bridges a link that stalls but stays up.

`scripts/check_tcp.py` runs a full-rate stream, checks every frame, connects again after an interruption and prints these counters. With `--pauses` it stops reading on purpose:

```powershell
.venv\Scripts\python scripts\check_tcp.py --shell COM15 --seconds 60 --pauses 1,3
```

## Related pages

- [USB interfaces, frame format](usb-schnittstellen.md#41-raw-mode-frame-format-v1): what the bytes mean
- [Data path and processing](firmware/datenpfad-und-verarbeitung.md): the capture ring that bridges short stalls
- [Latency and CAN Edge plan](superpowers/plans/2026-12-04-sensor-node-latency-and-can-edge.md): buffering across an outage and the gateway input
