# Manufacturer references

[Project overview](../../README.md) · [Wiring diagrams](../hardware/anschlussbilder.md) · [Firmware bring-up](../firmware/erste-inbetriebnahme.md)

This page lists the manufacturer documents behind the wiring, the firmware and the enclosure, with a local copy where one exists. Local PDFs are unmodified manufacturer copies. Links checked on 2026-12-02, checksums on 2026-12-22.

## STMicroelectronics

| Document | Project reference | Local copy | Manufacturer |
| --- | --- | --- | --- |
| DB4012 Rev. 4 · Kit data brief | Board photo on page 1 and both schematics on page 2 | [PDF](pdf/DB_steval-mki208v1k.pdf) | [ST](https://www.st.com/resource/en/data_brief/steval-mki208v1k.pdf) |
| STEVAL-MKI208V1K · Schematics | Sheet 1 covers STEVAL-MKI208V1 and STEVAL-MKIGIBV2 | [PDF](pdf/ST_STEVAL-MKI208V1K_Schaltplaene.pdf) | [ST](https://www.st.com/resource/en/schematic_pack/steval-mki208v1k_schematic.pdf) |
| DS12569 · IIS3DWB datasheet | Supply, interfaces, timing and registers | [PDF](pdf/ST_IIS3DWB_Datenblatt.pdf) | [ST](https://www.st.com/resource/en/datasheet/iis3dwb.pdf) |
| AN5444 · IIS3DWB application note | Power-up, SPI, FIFO and sensor operation | [PDF](pdf/ST_AN5444_IIS3DWB.pdf) | [ST](https://www.st.com/resource/en/application_note/dm00683267-iis3dwb-ultrawide-bandwidth-lownoise-3axis-digital-vibration-sensor-stmicroelectronics.pdf) |
| STEVAL-MKI208V1K · Bill of materials | Table 3 covers the MKIGIBV2 adapter | [PDF](pdf/ST_STEVAL-MKI208V1K_Stueckliste.pdf) | [ST](https://www.st.com/resource/en/bill_of_materials/steval-mki208v1k_bom.pdf) |

> [!NOTE]
> The published bill of materials is headed MKI209V1K. Its tables cover STEVAL-MKI208V1 and STEVAL-MKIGIBV2. The bill of materials and schematic disagree on INT2. The [wiring page](../hardware/verdrahtung.md) lists the continuity check to run before using it.

- **Manufacturing data.** The download for the ST Gerber archive timed out. The project pin assignments use the schematic and the kit photo. [ST product resources](https://www.st.com/en/evaluation-tools/steval-mki208v1k.html#all-resources) · [Gerber ZIP](https://www.st.com/resource/en/board_manufacturing_specification/steval-mki208v1k_gerber.zip)
- **Connector and driver.** Samtec documents the keyed J1 connector. ST publishes a platform-independent C driver. [Samtec SHF-106-01-L-D-SM](https://www.samtec.com/products/shf-106-01-l-d-sm) · [IIS3DWB reference driver](https://github.com/STMicroelectronics/iis3dwb-pid)
- **Evaluation hardware.** The kit documentation includes terms for development and evaluation. [Terms in the schematic package](pdf/ST_STEVAL-MKI208V1K_Schaltplaene.pdf#page=2)

## Seeed Studio

| Documentation | Reference |
| --- | --- |
| XIAO ESP32S3 pinout | [Seeed Studio · Hardware overview](https://wiki.seeedstudio.com/xiao_esp32s3_getting_started/#hardware-overview) · [Project pinout](../hardware/xiao-esp32s3-pinout.md) |
| XIAO ESP32S3 schematic | [Local PDF, sheet 4](pdf/Seeed_XIAO_ESP32S3_Schaltplan.pdf#page=4) · [Manufacturer PDF](https://files.seeedstudio.com/wiki/SeeedStudio-XIAO-ESP32S3/new-res/202003751_XIAO%20ESP32S3_v1.4_SCH_260226.pdf.pdf) |

Seeed links this schematic from the XIAO ESP32S3 resources. The PDF title is “XIAO ESP32-S3-Sense”. Sheet 4 shows the edge contacts documented in the XIAO pin map. [Seeed Studio · Resources](https://wiki.seeedstudio.com/xiao_esp32s3_getting_started/#resources)

## Espressif

| Documentation | Reference |
| --- | --- |
| Earlier reference · ESP32-S3-DevKitC-1 v1.1 | [Header pinout](https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s3/esp32-s3-devkitc-1/user_guide_v1.1.html#header-block) · [Local schematic](pdf/Espressif_ESP32-S3-DevKitC-1_V1.1_Schaltplan.pdf) · [Manufacturer PDF](https://dl.espressif.com/dl/schematics/SCH_ESP32-S3-DevKitC-1_V1.1_20221130.pdf) |
| ESP-IDF 6.0.2 | [Build system](https://docs.espressif.com/projects/esp-idf/en/v6.0.2/esp32s3/api-guides/build-system.html) · [C++](https://docs.espressif.com/projects/esp-idf/en/v6.0.2/esp32s3/api-guides/cplusplus.html) · [SPI Master](https://docs.espressif.com/projects/esp-idf/en/v6.0.2/esp32s3/api-reference/peripherals/spi_master.html) · [USB console](https://docs.espressif.com/projects/esp-idf/en/v6.0.2/esp32s3/api-guides/usb-serial-jtag-console.html) |

The wiring diagrams use the Seeed Studio XIAO ESP32S3 pin assignments. SPI, C++ and console details were checked against the ESP32-S3 documentation for ESP-IDF 6.0.2.

## BOPLA

| Document | Project reference | Local copy | Manufacturer |
| --- | --- | --- | --- |
| Euromas X XT 090604 WL · Drawing | Rail enclosure under study | [PDF](pdf/BOPLA_EuromasX_XT090604WL_Zeichnung.pdf) | [Links in the rework plan](../todo/modular-sensor-pcb-v1.1.md#7-rail-enclosure-bopla-euromas-x-xt-090604-wl) |
| Euromas X WL · Series base drawing | Legend of the dimensions a, b and c | [PDF](pdf/BOPLA_EuromasX_WL_Basiszeichnung.pdf) | [Links in the rework plan](../todo/modular-sensor-pcb-v1.1.md#7-rail-enclosure-bopla-euromas-x-xt-090604-wl) |

## Local PDF SHA-256 checksums

Paths are relative to this reference page. Check a file in PowerShell with `Get-FileHash <file>`.

```text
53c12ede6baeab9e92867ecd7c49861e8cdfc7988338fa1972aac52687a1c0f8  pdf/BOPLA_EuromasX_WL_Basiszeichnung.pdf
515283346bacafff823bbe72bea32e366c9001d9f6c2f5e0b33d4338b6426dcd  pdf/BOPLA_EuromasX_XT090604WL_Zeichnung.pdf
6f3561dab702d24ea18156326e109bfc8f16329a84065b5c85b54f3e30880a54  pdf/DB_steval-mki208v1k.pdf
f116b5d9f1fdce126e9a63d8450388eb11295d8322d831502fbc9729442b72e4  pdf/Espressif_ESP32-S3-DevKitC-1_V1.1_Schaltplan.pdf
15993097cd695d177af352f4664ca91290a99c833f51d122d1165ef222f9923c  pdf/Seeed_XIAO_ESP32S3_Schaltplan.pdf
5f7f33d0b1341d722160f8e5714b0129a6b5619dc3a22fe15695ef1a56d6b3bd  pdf/ST_AN5444_IIS3DWB.pdf
c73d5e0c9b9ec498955e4d409d2f1009e7a7949f36194001e1bd0fadc12f44df  pdf/ST_IIS3DWB_Datenblatt.pdf
ed0f12cf43020f348b3b98efbf35ceecd38493b80821451be3d98a7d0d408502  pdf/ST_STEVAL-MKI208V1K_Schaltplaene.pdf
4a81992cc4d0c891af9b8e0b4f99f3584d9fb50e1067743bfd3fddae7e9abd8d  pdf/ST_STEVAL-MKI208V1K_Stueckliste.pdf
```
