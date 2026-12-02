# Erste Inbetriebnahme mit ESP-IDF und C++

[Projektübersicht](../../README.md) · [Verdrahtung](../hardware/verdrahtung.md) · [Herstellerquellen](../referenz/quellen.md)

## 1. Baseline bauen und starten

Verwende **ESP-IDF 6.0.2**, die für dieses Projekt geprüfte Version. Eine ESP-IDF-Shell öffnen und die Befehle im Projektordner ausführen. [ESP-IDF-Buildsystem](https://docs.espressif.com/projects/esp-idf/en/v6.0.2/esp32s3/api-guides/build-system.html)

```powershell
idf.py --version
idf.py build
```

Die gemeinsame `sdkconfig.defaults` setzt den ESP32-S3 als Ziel und aktiviert die native USB-Serial/JTAG-Konsole. Die lokale `sdkconfig` kann diese Vorgaben überschreiben. Das Firmware-Image liegt nach dem Build unter `build/esp32s3_iis3dwb.bin`. [ESP-IDF-Konfiguration](https://docs.espressif.com/projects/esp-idf/en/v6.0.2/esp32s3/api-guides/kconfig/project-configuration-guide.html) · [Native USB-Konsole](https://docs.espressif.com/projects/esp-idf/en/v6.0.2/esp32s3/api-guides/usb-serial-jtag-console.html#software-configuration)

Wähle den aktuellen USB-Serial/JTAG-Port. Bei der Recherche war das auf dem Windows-Rechner **COM5**. Schließe vorher einen eventuell offenen seriellen Monitor.

```powershell
idf.py -p COM5 flash monitor
```

**Erwartete Startmeldung:** `ESP32-S3 baseline ready`. Dieser Schritt prüft den Start des C++-Programms und die USB-Ausgabe. Für den SPI-Test wird der unten beschriebene Registerzugriff ergänzt.

## 2. Sensor eindeutig identifizieren

> [!IMPORTANT]
> Die Sollantwort des IIS3DWB ist **`0x7B` im zweiten RX-Byte**. Sende **`8F 00`** in einer Transaktion und halte CS für beide Bytes Low. Erst nach bestandener Identitätsprüfung mit der Sensorkonfiguration fortfahren.

| Parameter | Einstellung |
| --- | --- |
| Verdrahtung | 4-Draht-SPI gemäß [GPIO-Tabelle](../hardware/verdrahtung.md) |
| Host und Ablauf | `SPI2_HOST`, Polling, `SPI_DMA_DISABLED` |
| SPI-Einstellungen | Modus 0, 1 MHz, MSB zuerst, Hardware-CS, `queue_size=1` |
| Transaktion | 16 Bit, Vollduplex, ohne zusätzliche Kommando-, Adress- oder Dummy-Phase |
| Einschaltwartezeit | Mindestens 10 ms nach stabiler Versorgung. 20 ms bieten Reserve, wenn die tatsächliche, aufgerundete Verzögerung eingehalten wird. |

Für die Implementierung `esp_driver_spi` in `main/CMakeLists.txt` unter `PRIV_REQUIRES` ergänzen. `driver/spi_master.h` einbinden, den Bus mit `spi_bus_initialize` anlegen und das Gerät mit `spi_bus_add_device` registrieren. Die unbenutzten Quad- und Octal-Datenleitungen auf `-1` setzen. Der Einstiegspunkt in `main.cpp` bleibt `extern "C" void app_main()`. [ESP-IDF SPI Master](https://docs.espressif.com/projects/esp-idf/en/v6.0.2/esp32s3/api-reference/peripherals/spi_master.html) · [C++ in ESP-IDF](https://docs.espressif.com/projects/esp-idf/en/v6.0.2/esp32s3/api-guides/cplusplus.html)

```cpp
// spi is an initialized spi_device_handle_t.
spi_transaction_t transaction{};
transaction.flags = SPI_TRANS_USE_TXDATA | SPI_TRANS_USE_RXDATA;
transaction.length = 16;
transaction.tx_data[0] = 0x8F;
transaction.tx_data[1] = 0x00;

ESP_ERROR_CHECK(spi_device_polling_transmit(spi, &transaction));
const uint8_t who_am_i = transaction.rx_data[1];
```

Register `WHO_AM_I` liegt auf `0x0F`. Bit 7 kennzeichnet einen SPI-Lesezugriff, daraus folgt das erste TX-Byte `0x8F`. Das erste RX-Byte verwerfen. Nach mehreren Neustarts wiederholt `0x7B` protokollieren. Bei `0x00`, `0xFF` oder wechselnden Werten zuerst Versorgung und Pinreihenfolge prüfen. Anschließend SCK, MOSI, MISO und CS möglichst gleichzeitig messen. [IIS3DWB-Datenblatt, Seiten 11–13 und 31](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=11) · [AN5444, Seite 20](../referenz/pdf/ST_AN5444_IIS3DWB.pdf#page=20)

## 3. Messwerte plausibilisieren

1. **Treiber anbinden.** Einen dokumentierten Commit des ST-Referenztreibers pinnen und den BSD-3-Clause-Hinweis beibehalten. `iis3dwb_reg.c` als C kompilieren und über `stmdev_ctx_t` an C++ anbinden. SPI-Callbacks geben bei Erfolg `0` zurück und melden Fehler mit einem von `0` verschiedenen Wert. Transfergrenzen und Zeitlimits vorsehen. [ST-Referenztreiber](https://github.com/STMicroelectronics/iis3dwb-pid)
2. **Konfigurieren.** Einen optionalen Software-Reset im Power-down starten und mit endlichem Timeout auf das gelöschte Resetbit warten. BOOT und Reset einzeln auslösen. Block Data Update (BDU) und Auto-Increment aktivieren. Für XYZ, ±2 g und nominal 26,667 kHz nennt ST `CTRL6_C=0x00` und `CTRL1_XL=0xA0`. Gesetzte Werte zurücklesen und protokollieren. [AN5444, Seiten 8–10 und 20](../referenz/pdf/ST_AN5444_IIS3DWB.pdf#page=8)
3. **Daten lesen.** Auf `STATUS_REG` (`0x1E`), Bit 0 (`XLDA`), warten und sechs Bytes ab `OUTX_L_A=0x28` zusammen lesen. Jede Achse ist ein vorzeichenbehafteter 16-Bit-Wert im Little-Endian-Format. BDU schützt das Low/High-Byte-Paar einer Achse. Für zusammengehörige Samples im Messbetrieb den FIFO einsetzen. [IIS3DWB-Datenblatt, Registerbeschreibung](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=31)
4. **Lageprobe machen.** Bei Standardfilterung (`FDS=0`, `LPF2_XL_EN=0`) die ersten 12 Samples verwerfen. Bei ±2 g beträgt die typische Empfindlichkeit 0,061 mg/LSB. Mit DC-tauglicher Filterung sollte dieselbe Achse nach oben und nach unten ungefähr +1 g und −1 g liefern, abhängig vom Achsensinn. Die beiden anderen Achsen liegen näher an 0. [AN5444, Seiten 8–10](../referenz/pdf/ST_AN5444_IIS3DWB.pdf#page=8)

## 4. Kontinuierlich mit FIFO erfassen

| Größe bei 26,667 kHz | Richtwert |
| --- | --- |
| FIFO-Nennkapazität | 512 Einträge zu 7 Byte (1 Byte Tag, 6 Byte XYZ) |
| Pufferzeit ab leerem FIFO | ca. 19,2 ms bei ausschließlich Beschleunigungsdatensätzen |
| SPI-Nutzlast einschließlich Tags | ca. 187 kB/s beziehungsweise 1,49 Mbit/s vor Bus-Overhead |
| SPI-Takt für erste FIFO-Tests | ca. 5 MHz nach erfolgreicher 1-MHz-Identitätsprüfung |
| Maximale Sensor-SPI-Frequenz | 10 MHz laut Datenblatt |

- **Puffer leeren.** INT1 meldet den FIFO-Watermark an einen Task. Der Task liest in Blöcken per SPI/DMA, wertet Tags aus und übergibt die Daten an einen begrenzten Ringpuffer. Zusatzdaten verringern die verbleibende Zeitreserve.
- **Verluste sichtbar machen.** Überläufe, SPI-Fehler, Datenlücken und Sequenzen zählen. Daten in Binärblöcken ausgeben und Aufnahmezeitpunkte der Samples getrennt von der Empfangszeit des Blocks definieren.
- **Rate nachweisen.** Signalqualität bei höherem Takt prüfen und einen Dauerlauf unter der späteren Last protokollieren. Für Spektralmessungen Montage, Abtastrate, Filter und gegebenenfalls Dezimation einzeln berücksichtigen. Modus 0 beibehalten. Für Modus 3 dokumentiert ST zusätzlich höchstens 25 µs bei gleichzeitig aktivem CS und hohem SCK während des FIFO-Lesens. [AN5444, FIFO ab Seite 22](../referenz/pdf/ST_AN5444_IIS3DWB.pdf#page=22) · [ST-Datenblatt, SPI-Timing](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=8)
