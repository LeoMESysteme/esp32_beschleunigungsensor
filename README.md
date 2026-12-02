# ESP32-S3 mit IIS3DWB

C++-Firmware und Anschlussdokumentation für einen dreiachsigen Vibrationssensor. Die Sensorplatine **STEVAL-MKI208V1** ist über das Original-Flachbandkabel mit dem **STEVAL-MKIGIBV2** verbunden. Der ESP32-S3 wird an den DIL24-Stiftleisten des Adapters angeschlossen.

| Projektstand | Ergebnis |
| --- | --- |
| Firmware-Basis | ESP-IDF **6.0.2**, Ziel **ESP32-S3**, C++-Einstieg und native USB-Konsole |
| Anschlussplanung | **3,3 V**, **4-Draht-SPI**, Modus **0** |
| Erste Sensorprüfung | `WHO_AM_I` (`0x0F`) bei **1 MHz** lesen, Sollwert **`0x7B`** |
| Hardware | Konkrete ESP32-S3-Trägerplatine, Verdrahtung und Sensorantwort am Aufbau prüfen |

## Schnellstart

1. **Firmware bauen.** In einer ESP-IDF-6.0.2-Shell im Projektordner `idf.py build` ausführen. Die Baseline enthält eine Startmeldung über USB-Serial/JTAG. Der Sensorzugriff ist im Leitfaden beschrieben.
2. **Hardware zuordnen.** ESP-Platinenvariante bestimmen und die [Anschlussbilder](docs/hardware/anschlussbilder.md) mit dem eigenen Aufbau vergleichen.
3. **In Betrieb nehmen.** Die [Verdrahtung prüfen](docs/hardware/verdrahtung.md) und anschließend den [C++-Leitfaden](docs/firmware/erste-inbetriebnahme.md) für den ersten Registerzugriff verwenden.

## Projektstruktur

| Pfad | Inhalt |
| --- | --- |
| `main/` | C++-Einstiegspunkt der Firmware |
| `sdkconfig.defaults` | Gemeinsame Vorgaben für Zielchip und USB-Konsole |
| [`docs/hardware/`](docs/hardware/anschlussbilder.md) | Signalwege, DIL24-Draufsicht, GPIO-Belegung und Prüfschritte |
| [`docs/firmware/`](docs/firmware/erste-inbetriebnahme.md) | Build, Flash, Identitätsprüfung und Ausblick auf FIFO-Erfassung |
| [`docs/referenz/`](docs/referenz/quellen.md) | Schaltpläne, Datenblätter, Versionsstand und Prüfsummen |

> [!TIP]
> In Obsidian den Projektordner als Vault öffnen und mit diesem README beginnen. Die relativen Markdown-Links bleiben beim Wechsel zwischen Vault und Repository nutzbar.

Erzeugte Build-Dateien, die lokale `sdkconfig`, der Obsidian-Arbeitsbereich und Board-Notizen unter `docs/lokal/` sind in `.gitignore` aufgeführt.
