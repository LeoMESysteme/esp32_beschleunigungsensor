# Verdrahtung und elektrische Prüfung

[Projektübersicht](../../README.md) · [Anschlussbilder](anschlussbilder.md) · [Firmware-Einstieg](../firmware/erste-inbetriebnahme.md)

> [!WARNING]
> **Versorge VDD und VDDIO mit regulierten 3,3 V und verbinde die Masse.** 5 V oder USB-VBUS dürfen weder an die Sensorversorgung noch an die Signalleitungen. Der MKIGIBV2 leitet Versorgung und Signale passiv weiter.

## Anschlussbelegung für 4-Draht-SPI

Der ESP32-S3 wird am DIL24-Ausgang des grünen MKIGIBV2 angeschlossen. Die Kontakte sind auf der zweiten Leiste **JP2 von 13 bis 24** nummeriert. Die Spalte **ST-J1** bezeichnet den Pin am Flachbandkabel auf beiden ST-Platinen. [ST-Schaltplan, Blatt 1](../referenz/pdf/ST_STEVAL-MKI208V1K_Schaltplaene.pdf#page=1) · [Kit-Datenblatt, Seite 2](../referenz/pdf/DB_steval-mki208v1k.pdf#page=2)

| Signal | MKIGIBV2 · DIL24 | ST-J1 | ESP32-S3 · Vorschlag | Richtung |
| --- | --- | --- | --- | --- |
| VDD | `JP1/1` | `1` | `3V3` | ESP → Sensor |
| VDDIO | `JP1/2` | `3` | dieselbe `3V3`-Schiene | ESP → Sensor |
| GND | `JP2/13` | `2` | `GND` | gemeinsam |
| CS · aktiv Low | `JP2/19` | `10` | `GPIO10` | ESP → Sensor |
| SCK · SCL/SPC | `JP2/20` | `8` | `GPIO12` | ESP → Sensor |
| MOSI · SDA/SDI | `JP2/21` | `6` | `GPIO11` | ESP → Sensor |
| MISO · SDO/SA0 | `JP2/22` | `4` | `GPIO13` | Sensor → ESP |
| INT1 · optional | `JP2/14` | `11` | offen oder `GPIO14` als Eingang ohne Pull-up | Sensor → ESP |
| INT2 · optional | `JP2/15` | `12` | offen | Sensor → ESP |

Die GPIOs setzen voraus, dass sie am konkreten Board herausgeführt und frei sind. Natives USB belegt **GPIO19 und GPIO20 am Chip**. Die Steckerpositionen J1/19 und J1/20 am DevKitC-1 v1.1 führen dagegen GPIO13 und GPIO14. Bei weiteren GPIOs Strapping-Pins GPIO0/3/45/46 und modulabhängig für Flash oder PSRAM reservierte Pins berücksichtigen. [Espressif-Headerbelegung](https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s3/esp32-s3-devkitc-1/user_guide_v1.1.html#header-block)

### Zusatzkontakte und INT2

- **JP1/3–6** sind OCS, CSX, SDX und OSDO. OCS gehört zur optionalen R1-Route. Die drei übrigen Kontakte enden an den auf der Sensorplatine unbelegten J1-Pins 5, 7 und 9. Für den IIS3DWB frei lassen.
- **JP1/7–12, JP2/16–18 und JP2/23–24** sind laut Schaltplan unbelegt. Die vier 33-Ω-Widerstände auf der Sensorplatine liegen in Serie in den SPI-Leitungen.
- **INT2** ist im Schaltplan über R2 (0 Ω) auf JP2/15 geführt, R1 ist dort als unbestückt markiert. Die Stückliste führt R1 auf und lässt R2 weg. Vor einer späteren INT2-Nutzung den Durchgang **J1/12 → JP2/15** am stromlosen Adapter messen. [ST-Schaltplan, Blatt 1](../referenz/pdf/ST_STEVAL-MKI208V1K_Schaltplaene.pdf#page=1) · [ST-Stückliste, Tabelle 3](../referenz/pdf/ST_STEVAL-MKI208V1K_Stueckliste.pdf#page=1)

## Checkliste vor dem ersten SPI-Test

- [ ] **Strom trennen.** ESP und Sensor vollständig stromlos machen. Falls der Adapter auf einem STEVAL-MKI109V3 sitzt, den Adapter für diesen Aufbau abziehen. Eine gemeinsame 3,3-V-Versorgung für beide Sensoranschlüsse vorsehen und Rückspeisung vermeiden. [ST UM2116, Seite 37](https://www.st.com/resource/en/user_manual/dm00331058-stevalmki109v3-professional-mems-tool-motherboard-for-mems-adapter-boards-stmicroelectronics.pdf#page=37)
- [ ] **Stecker ausrichten.** Pin 1 und Steckerkodierung beider J1 prüfen. Bei einem Ersatzkabel die Pinpaare durchmessen, insbesondere 1→1, 2→2 und 3→3. [Anschlussbilder](anschlussbilder.md)
- [ ] **Versorgung durchmessen.** Durchgang von DIL `JP1/1 → J1/1`, `JP1/2 → J1/3` und `JP2/13 → J1/2` prüfen. Zwischen 3V3 und GND auf Kurzschluss prüfen. Bei Versorgung über den ESP den 3V3-Pin als geeigneten Abgriff bestätigen.
- [ ] **Einschalten und messen.** VDD und VDDIO am Adapter jeweils gegen GND messen. IIS3DWB-Betriebsbereich: VDD 2,1–3,6 V, VDDIO 1,62 V bis VDD + 0,1 V. INT1 muss beim Einschalten Low oder offen sein. Für den ersten Test INT1 offen lassen. [IIS3DWB-Datenblatt, Seiten 6 und 9](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=6) · [AN5444, Seite 3](../referenz/pdf/ST_AN5444_IIS3DWB.pdf#page=3)
- [ ] **SPI starten.** Kurze Jumper verwenden, CS im Ruhezustand High halten und mit Modus 0 bei 1 MHz beginnen. Dann die [Gerätekennung lesen](../firmware/erste-inbetriebnahme.md).

## I²C für eine Registerdiagnose

ST beschreibt I²C nur für den Einzelachsenbetrieb. Für eine Registerprobe kann der ESP32-S3 mit 100 kHz starten. Seine I²C-Master-Obergrenze beträgt 400 kHz. SPI-Ausgänge währenddessen deaktivieren. [IIS3DWB-Datenblatt, Seiten 11 und 24](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=11) · [ESP-IDF-I²C](https://docs.espressif.com/projects/esp-idf/en/v6.0.2/esp32s3/api-reference/peripherals/i2c.html)

| Adapterpin | Beschaltung für I²C |
| --- | --- |
| `JP2/19` · CS | Fest auf VDDIO |
| `JP2/22` · SA0 | GND → 7-Bit-Adresse `0x6A`, VDDIO → `0x6B` |
| `JP2/21` · SDA | Pull-up nach 3,3 V |
| `JP2/20` · SCL | Pull-up nach 3,3 V |

Bei kurzen Leitungen sind 4,7 kΩ pro Busleitung ein Startwert. Vorhandene Pull-ups und Buskapazität berücksichtigen. Der ESP-IDF-Treiber erwartet die 7-Bit-Adresse. `0xD5` und `0xD7` im ST-C-Treiber sind 8-Bit-Konstanten.
