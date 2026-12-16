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

TCP is a read-only live feed on the local network. It uses neither TLS nor client authentication. The connection starts a capture in the selected mode. A network or socket error ends the TCP capture, as does a frame that cannot be queued within half a second. The next connection starts a new capture with fresh indices. There is no replay, final STATUS after a disconnected socket, or simultaneous USB data feed. GSVmulti and the browser live viewer use USB.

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

Earlier values are in the [optimisation catalogue](firmware/optimierungen.md#measured-starting-point-2026-12-11).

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
