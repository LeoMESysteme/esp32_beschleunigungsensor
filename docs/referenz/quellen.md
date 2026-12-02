# Herstellerquellen

[Projektübersicht](../../README.md) · [Anschlussbilder](../hardware/anschlussbilder.md) · [Firmware-Einstieg](../firmware/erste-inbetriebnahme.md)

**Quellenstand:** 2. Dezember 2026. Die PDFs liegen lokal in der Herstellerfassung vor.

## STMicroelectronics

| Dokument | Fundstelle für dieses Projekt | Lokale Kopie | Hersteller |
| --- | --- | --- | --- |
| DB4012 Rev. 4 · Kit-Datenbrief | Seite 1 mit Platinenfoto, Seite 2 mit beiden Schaltplänen | [PDF](pdf/DB_steval-mki208v1k.pdf) | [ST](https://www.st.com/resource/en/data_brief/steval-mki208v1k.pdf) |
| STEVAL-MKI208V1K · Schaltpläne | Blatt 1 mit STEVAL-MKI208V1 und STEVAL-MKIGIBV2 | [PDF](pdf/ST_STEVAL-MKI208V1K_Schaltplaene.pdf) | [ST](https://www.st.com/resource/en/schematic_pack/steval-mki208v1k_schematic.pdf) |
| DS12569 · IIS3DWB-Datenblatt | Versorgung, Bus, Timing und Register | [PDF](pdf/ST_IIS3DWB_Datenblatt.pdf) | [ST](https://www.st.com/resource/en/datasheet/iis3dwb.pdf) |
| AN5444 · IIS3DWB-Anwendungsnotiz | Einschalten, SPI, FIFO und Sensorbetrieb | [PDF](pdf/ST_AN5444_IIS3DWB.pdf) | [ST](https://www.st.com/resource/en/application_note/dm00683267-iis3dwb-ultrawide-bandwidth-lownoise-3axis-digital-vibration-sensor-stmicroelectronics.pdf) |
| STEVAL-MKI208V1K · Stückliste | Tabelle 3 zum Adapter MKIGIBV2 | [PDF](pdf/ST_STEVAL-MKI208V1K_Stueckliste.pdf) | [ST](https://www.st.com/resource/en/bill_of_materials/steval-mki208v1k_bom.pdf) |

> [!NOTE]
> Der Kopf der veröffentlichten Stückliste nennt MKI209V1K. Die Tabellen führen STEVAL-MKI208V1 und STEVAL-MKIGIBV2 auf. Für INT2 widersprechen sich Stückliste und Schaltplan. Vor der Nutzung den Durchgang am Adapter messen. Die [Verdrahtung](../hardware/verdrahtung.md) nennt die Messpunkte.

- **Herstellungsdaten.** Das von ST gelistete Gerber-ZIP war bei der Recherche wegen eines Timeouts nicht lokal abrufbar. Die Pinzuordnung stützt sich auf Schaltplan und Kit-Foto. [ST-Produktressourcen](https://www.st.com/en/evaluation-tools/steval-mki208v1k.html#all-resources) · [Gerber-ZIP](https://www.st.com/resource/en/board_manufacturing_specification/steval-mki208v1k_gerber.zip)
- **Stecker und Treiber.** Samtec dokumentiert den polarisierten J1-Stecker. ST veröffentlicht einen plattformunabhängigen Treiber in C. [Samtec SHF-106-01-L-D-SM](https://www.samtec.com/products/shf-106-01-l-d-sm) · [IIS3DWB-Referenztreiber](https://github.com/STMicroelectronics/iis3dwb-pid)
- **Evaluationshardware.** Die Kit-Unterlagen enthalten die Nutzungsbedingungen für Entwicklung und Tests. [Evaluationsbedingungen im Schaltplanpaket](pdf/ST_STEVAL-MKI208V1K_Schaltplaene.pdf#page=2)

## Espressif

| Dokumentation | Fundstelle |
| --- | --- |
| ESP32-S3-DevKitC-1 v1.1 | [Headerbelegung](https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s3/esp32-s3-devkitc-1/user_guide_v1.1.html#header-block) · [Schaltplan lokal](pdf/Espressif_ESP32-S3-DevKitC-1_V1.1_Schaltplan.pdf) · [Hersteller-PDF](https://dl.espressif.com/dl/schematics/SCH_ESP32-S3-DevKitC-1_V1.1_20221130.pdf) |
| ESP-IDF 6.0.2 | [Buildsystem](https://docs.espressif.com/projects/esp-idf/en/v6.0.2/esp32s3/api-guides/build-system.html) · [C++](https://docs.espressif.com/projects/esp-idf/en/v6.0.2/esp32s3/api-guides/cplusplus.html) · [SPI Master](https://docs.espressif.com/projects/esp-idf/en/v6.0.2/esp32s3/api-reference/peripherals/spi_master.html) · [USB-Konsole](https://docs.espressif.com/projects/esp-idf/en/v6.0.2/esp32s3/api-guides/usb-serial-jtag-console.html) |

Die DevKitC-1-v1.1-Unterlagen dienen als Referenz für die Steckerpositionen. Die Version der tatsächlichen Trägerplatine wird am Aufbau bestätigt.

Context7 lieferte eine ESP32-S3-Referenz für ESP-IDF 5.5 und einen gemeinsamen Index für `release-v6.0`. Die SPI-, C++- und Konsolenangaben wurden zusätzlich in der ESP32-S3-Dokumentation für 6.0.2 geprüft.

## SHA-256 der lokalen PDFs

Die Dateinamen sind relativ zu dieser Quellenseite angegeben.

```text
6f3561dab702d24ea18156326e109bfc8f16329a84065b5c85b54f3e30880a54  pdf/DB_steval-mki208v1k.pdf
f116b5d9f1fdce126e9a63d8450388eb11295d8322d831502fbc9729442b72e4  pdf/Espressif_ESP32-S3-DevKitC-1_V1.1_Schaltplan.pdf
5f7f33d0b1341d722160f8e5714b0129a6b5619dc3a22fe15695ef1a56d6b3bd  pdf/ST_AN5444_IIS3DWB.pdf
c73d5e0c9b9ec498955e4d409d2f1009e7a7949f36194001e1bd0fadc12f44df  pdf/ST_IIS3DWB_Datenblatt.pdf
ed0f12cf43020f348b3b98efbf35ceecd38493b80821451be3d98a7d0d408502  pdf/ST_STEVAL-MKI208V1K_Schaltplaene.pdf
4a81992cc4d0c891af9b8e0b4f99f3584d9fb50e1067743bfd3fddae7e9abd8d  pdf/ST_STEVAL-MKI208V1K_Stueckliste.pdf
```
