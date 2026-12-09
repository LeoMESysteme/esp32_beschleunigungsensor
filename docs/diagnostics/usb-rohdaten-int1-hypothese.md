# USB-Rohdatenfehler am IIS3DWB – Hypothese und A/B-Test für INT1

**Stand 9. Dezember 2026, nach Lauf 138.** Mein erster Fixversuch wäre, den FIFO-Schwellwert-Ausgang INT1 im IIS3DWB abzuschalten und den FIFO zeitgesteuert auszulesen. Ziel bleibt die lückenlose USB-Rohdatenaufnahme bei voller Samplerate. Der vorgeschlagene Versuch steht noch aus.

## Warum der FIFO-Schwellwert verdächtig ist

Die Firmware setzt die Schwelle auf 64 XYZ-Einträge. Bei 5 MHz SPI dauert das Lesen eines Eintrags mit sieben Bytes rund 11,2 µs. Der Sensor legt alle 37,5 µs einen neuen Eintrag ab. Der Füllstand sinkt während des Lesens also im Mittel um rund 0,70 Einträge pro gelesenem Eintrag. Aus dem gemessenen Startfüllstand lässt sich damit abschätzen, wann der FIFO erstmals auf 63 Einträge fällt. [ST-Anwendungsnotiz AN5444, Abschnitt 6](../referenz/pdf/ST_AN5444_IIS3DWB.pdf#page=22)

| Lauf | Füllstand vor dem Burst | Schwelle unterschritten nach ca. | Erste protokollierte Auffälligkeit |
| --- | ---: | ---: | --- |
| 1 | 79 | 23 gelesenen Einträgen | Daten kippen in Eintrag 24 |
| 2 | 93 | 43 gelesenen Einträgen | Ab Eintrag 45 nur noch `0xFF` |
| 5 | 93 | 43 gelesenen Einträgen | Daten kippen in Eintrag 43 |
| 20 | 88 | 36 gelesenen Einträgen | Falscher Tag in Eintrag 37 |

Der Füllstand wurde vor dem Burst gelesen. Bis zum ersten FIFO-Datenbyte können weitere Samples eintreffen. Auch kann bereits ein Datenbyte beschädigt sein, bevor der nächste Tag den Fehler sichtbar macht. Für die späteren Fehler bei Eintrag 4 sagt dieselbe Rechnung einen Startfüllstand um 65–67 voraus. In der späteren Testtabelle fehlt dieser Messwert. Beim nächsten Lauf sollten Füllstand und erste fehlerhafte Position als Wertepaar erfasst werden. [Läufe 1–5](spi-fifo-debugging.md#92-captures) · [Lauf 20](spi-fifo-debugging.md#102-runs-6-20)

## Was die bisherigen Tests eingrenzen

- **INT1 war im Sensor weiterhin eingeschaltet.** Bei den Versuchen mit abgezogenem Kabel schrieb die Firmware weiterhin `INT1_CTRL = 0x08`. Der Ausgang am Sensor konnte beim Schwellenwechsel schalten, auch wenn am ESP keine Flanke ankam. Für denselben IIS3DWB berichtet ein anderer Entwickler von stundenlang stabiler Erfassung, nachdem er den Ausgang im Register deaktiviert und auf zeitgesteuertes Auslesen umgestellt hatte. Ob derselbe Mechanismus unseren Fehler auslöst, ist offen. [Sensortreiber](../../main/iis3dwb.cpp) · [ST-Datenblatt, Register INT1_CTRL](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf) · [Erfahrungsbericht in der ST Community](https://community.st.com/mems-sensors-48/errata-sheet-for-iis3dwb-3139)
- **USB-Last reproduziert den Fehler über beide Ports.** Ohne geöffnete Ports liefen fünfmal 30 Sekunden sauber. Rund 152 kB/s an Shell-Antworten reichten im Monitoring-Profil für drei Fehler bei Eintrag 4. Auch mit USB-Gate traten Fehler auf, obwohl beim Burststart kein USB-IN-Endpunkt als belegt gemessen wurde. Wie die Last den Fehler begünstigt, ist offen. [Selbsttest](spi-fifo-debugging.md#142-self-test-without-host-traffic-runs-96-100) · [Shell-Lasttest](spi-fifo-debugging.md#145-usb-load-on-the-shell-port-runs-110-113) · [USB-Gate](spi-fifo-debugging.md#153-results-with-the-gate-firmware)
- **Die falschen Daten sind bereits im SPI-Burst erkennbar.** In Lauf 20 erschienen mitten in den FIFO-Daten mehrere Konfigurationsregister in der richtigen Reihenfolge, darunter die Sensorkennung `0x7B`. Andere Läufe zeigten einen um ein Bit verschobenen Datenstrom. Ob beide Fehlerbilder dieselbe Ursache haben, bleibt offen. [Registerfolge in Lauf 20](spi-fifo-debugging.md#106-run-20-the-register-map-inside-the-fifo-burst) · [Bitverschiebung in Lauf 40](spi-fifo-debugging.md#123-series-a-series-resistors-runs-31-40)

## Erster Versuch – nur den Ausgang im Sensor umschalten

Ein Diagnose-Build erhält zwei Einstellungen. In **A** gilt `INT1_CTRL = 0x08` (Schwellwert auf INT1), in **B** gilt `INT1_CTRL = 0x00` (Ausgang deaktiviert). Nach jedem Sensorreset die gewählte Variante setzen und zurücklesen. Auch der Registercheck muss den zugehörigen Sollwert prüfen.

In beiden Varianten fragt der ESP den FIFO im selben Takt ab und verwendet INT1 nicht zum Aufwecken. Gleicher Aufbau, gleiche USB-Last, SPI-Modus 0 bei 5 MHz, gleiche FIFO-Schwelle und gleiche Leseblockgröße von je 64 Einträgen. Der bestehende 4-ms-Wartepfad ist ein Ausgangspunkt für die zeitgesteuerte Abfrage. [Erfassung und Wartepfad](../../main/xyz_capture.cpp)

A und B abwechselnd unter voller USB-Rohdatenlast laufen lassen. Pro Lauf Dauer, Samples, FIFO-Füllstand vor dem fehlerhaften Burst, erste beschädigte Stelle sowie Tagfehler, FIFO-Überläufe und verworfene Blöcke festhalten.

| Ergebnis | Folgerung |
| --- | --- |
| A fällt wiederholt aus, B bleibt sauber | INT1 deaktiviert lassen und zeitgesteuertes Auslesen als Fix prüfen. Zur Abnahme eine Stunde mit aktiver Shell, voller Samplerate und ohne Datenlücken oder Fehler aufzeichnen und die Datei verifizieren. |
| A und B fallen aus | Die interne FIFO-Schwelle bei unverändertem Abfragetakt verschieben und die Fehlerposition vergleichen. |
| A und B bleiben sauber | Der Versuch trennt die Wirkung des Ausgangs noch nicht. Mit der bisherigen interruptgesteuerten Erfassung unter derselben Last gegenprüfen, ob bereits der geänderte Lesezeitpunkt das Fehlerbild beeinflusst. |

## Zweiter Versuch – prüfen, ob die Fehlerstelle mitwandert

Bei unverändertem Abfragetakt und **64 Einträgen pro Leseblock** nur die im Sensor programmierte Schwelle von **64 auf 56** setzen. Bei gleichem Startfüllstand müsste die Fehlerstelle rund **elf Einträge später** liegen (8 / 0,70). Deshalb die gemessenen Startfüllstände mitvergleichen.

Wandert die Fehlerstelle wie vorhergesagt, wäre der nächste Fixversuch, die ungenutzte Sensorschwelle oberhalb des im Normalbetrieb beobachteten Füllstands zu setzen. Bleibt die Stelle gleich, den fehlerhaften Burst am Sensor mit kurzer Massefeder untersuchen. Besonders auf SCK, CS und VDDIO achten und die INT1-Flanke, soweit messbar, zeitlich zuordnen. Der vorhandene D3-Trigger markiert die Erkennung des Fehlers zeitversetzt. Beim ursprünglichen DMA-Ablauf liegt der fehlerhafte Burst vor dem Burst, der beim Trigger gerade läuft. [Trigger und Oszilloskopaufbau](spi-fifo-debugging.md#42-scope-trigger-on-pad-d3)
