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

Measured on 2026-12-11 after merging Wi-Fi into the field firmware, Wi-Fi not started (no credentials): 162 KB free internal heap at idle, 135 KB free and a largest block of 92 KB after a 30 s full-rate USB capture, PSRAM 2.4 MB free. The same capture without the Wi-Fi code left 172 KB. Core 1 load is unchanged at 19.2 %. The Wi-Fi IRAM options (`CONFIG_ESP_WIFI_IRAM_OPT`, `CONFIG_ESP_WIFI_RX_IRAM_OPT`, about 20 KB) and the static Wi-Fi and lwIP data account for most of the difference. The driver allocates its static RX buffers and, under load, dynamic buffers from internal RAM when the station starts, so measure `status` with the station connected and a TCP capture running before a field deployment. If the heap runs short, `CONFIG_SPIRAM_TRY_ALLOCATE_WIFI_LWIP` moves Wi-Fi and lwIP buffers to PSRAM ([optimisation catalogue](firmware/optimierungen.md)).
