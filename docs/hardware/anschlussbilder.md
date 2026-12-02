# Signalwege und Pinout

[Projektübersicht](../../README.md) · [Verdrahtung](verdrahtung.md) · [Herstellerquellen](../referenz/quellen.md)

## Signalweg

Das Original-Flachbandkabel verbindet **J1 mit J1**. Die Jumper zum ESP32-S3 gehen an **JP1 und JP2** des MKIGIBV2. Die Pfeile markieren die Signalrichtung. Die gestrichelte INT1-Leitung ist optional.

```mermaid
flowchart LR
    sensor["STEVAL-MKI208V1<br/>IIS3DWB"]
    adapter["STEVAL-MKIGIBV2<br/>DIL24 · JP1 und JP2"]
    esp["ESP32-S3<br/>3V3 und GPIOs"]
    sensor <-->|"Kabel J1 ↔ J1"| adapter
    esp -->|"3V3 → DIL 1 + 2"| adapter
    esp ---|"GND — DIL 13"| adapter
    esp -->|"GPIO10 → DIL 19 CS"| adapter
    esp -->|"GPIO12 → DIL 20 SCK"| adapter
    esp -->|"GPIO11 → DIL 21 MOSI"| adapter
    adapter -->|"DIL 22 MISO → GPIO13"| esp
    adapter -.->|"DIL 14 INT1 → GPIO14"| esp
```

## DIL24-Draufsicht

Lege den grünen Adapter mit dem **schwarzen J1-Stecker nach oben** und drehe ihn so, dass das **quadratische DIL-Pad 1 links unten** liegt. Auf der Lötseite ist die Ansicht gespiegelt.

![Draufsicht auf den MKIGIBV2. JP2 oben von Pin 24 bis 13, JP1 unten von Pin 1 bis 12. Das quadratische Pad markiert Pin 1.](../assets/mkigibv2-dil24.svg)

[Draufsicht in Originalgröße öffnen](../assets/mkigibv2-dil24.svg)

**J1 am Flachbandkabel.** Im Kit-Foto liegt die `1` am J1-Stecker der blauen Sensorplatine rechts oben und am J1-Stecker der grünen Adapterplatine links unten. Orientiere das Kabel am jeweiligen Aufdruck und an der Steckerkodierung. DIL-Pin 1 und J1-Pin 1 liegen an verschiedenen Steckern. [ST-Kit-Foto, Seite 1](../referenz/pdf/DB_steval-mki208v1k.pdf#page=1) · [ST-Schaltplan, Blatt 1](../referenz/pdf/ST_STEVAL-MKI208V1K_Schaltplaene.pdf#page=1)

## ESP-Steckerpositionen

Die Positionen gelten für die **Espressif-Referenzplatine DevKitC-1 v1.1**. Gleiche Modell- und GPIO-Beschriftung mit dem konkreten ESP32-S3-Board ab. [Espressif-Headerbelegung](https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s3/esp32-s3-devkitc-1/user_guide_v1.1.html#header-block)

| Signal | Aufdruck am ESP | DevKitC-1 v1.1 | DIL am MKIGIBV2 |
| --- | --- | --- | --- |
| Versorgung | `3V3` | `J1/1` oder `J1/2` | **`JP1/1` und `JP1/2`** |
| Masse | `GND` oder `G` | z. B. `J1/22` | `JP2/13` |
| CS | `10` | `J1/16` | `JP2/19` |
| SCK | `12` | `J1/18` | `JP2/20` |
| MOSI | `11` | `J1/17` | `JP2/21` |
| MISO | `13` | `J1/19` | `JP2/22` |
| INT1 · optional | `14` | `J1/20` | `JP2/14` |

Für den Ersttest bleiben INT1 und INT2 offen. Die [Verdrahtungsseite](verdrahtung.md) enthält die vollständige Tabelle mit J1-Kontakten und die Hinweise zur INT2-Bestückung.
