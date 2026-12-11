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

- Record for one hour over TCP with the node in its target network. Check association stability and RSSI and correlate any firmware disconnects with the TCP capture.
- With matching capture settings, compare the CAN Edge reader's results for a USB capture and a TCP capture, including INFO, STATS, EVENT and RAW interpretation.
- Interrupt the network and confirm that the old TCP session closes and the next connection starts with a new INFO. Return to USB and exercise the live viewer.

## Memory

Measured on 2026-12-11 with `status` on the field firmware with Wi-Fi, after the capture ring and the Wi-Fi and lwIP buffers moved to PSRAM (`EXT_RAM_BSS_ATTR`, `CONFIG_SPIRAM_TRY_ALLOCATE_WIFI_LWIP`):

| Situation | Free internal heap | Largest block | PSRAM free | Core 1 |
| --- | --- | --- | --- | --- |
| Wi-Fi off, idle | 210 KB | 160 KB | 2315 KB | – |
| Wi-Fi off, after 60 s of full-rate USB capture | 183 KB | 136 KB | 2315 KB | 19.6 % |
| Wi-Fi connected (RSSI −65 dBm), monitoring profile over TCP, during the capture | 103 KB | 62 KB | 2250 KB | 13.5 % |
| Wi-Fi connected, full-rate profile over TCP, during the capture | 103 KB | 62 KB | 2250 KB | 22.2 % |

- **The station takes about 80 KB of internal RAM** when connected and streaming. 103 KB stay free with a largest block of 62 KB. An HTTP server or a second connection needs a new measurement.
- **Before the move** the same firmware left 135 KB free with a largest block of 92 KB after a 30 s USB capture (162 KB idle). Without the Wi-Fi code it was 172 KB. The Wi-Fi IRAM options (`CONFIG_ESP_WIFI_IRAM_OPT`, `CONFIG_ESP_WIFI_RX_IRAM_OPT`, about 20 KB) and the static Wi-Fi and lwIP data account for most of that difference.
- **Throughput and ring:** 193.4 KiB/s at full rate and 14.1 KiB/s in the monitoring profile, without receive stalls. The capture ring peaked at 48 to 51 of 128 blocks at full rate over TCP, against 16 over USB. There were no FIFO, SPI or tag errors and no dropped blocks.
- **Recordings:** both TCP recordings parsed with correct CRC and sequence. They end without a final STATUS because the client closed the socket, as described [above](#select-tcp).

The one-hour TCP run under [hardware acceptance](#hardware-acceptance) is still due, because the ring peak over TCP is three times the USB peak. See the [optimisation catalogue](firmware/optimierungen.md#measured-starting-point-2026-12-11) for the full history.
